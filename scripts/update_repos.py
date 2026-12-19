"""Regenerate the repository tables in README.md.

The repository list and its grouping come from repos.txt in github-backup-vault.
Descriptions and languages come from the GitHub API; repos.json overrides them.
A repository marked "# hide" in repos.txt, or not public, is left out.
"""
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote

LIST_URL = "https://raw.githubusercontent.com/taka1156/github-backup-vault/master/repos.txt"
ROOT = Path(__file__).resolve().parent.parent
START, END = "<!-- repos:start -->", "<!-- repos:end -->"

# language: (label, color, logo, logo color)
BADGES = {
    "JavaScript": ("JS", "F7DF1E", "javascript", "black"),
    "TypeScript": ("TS", "3178C6", "typescript", "white"),
    "Go": ("Go", "00ADD8", "go", "white"),
    "Python": ("Python", "3776AB", "python", "white"),
    "HTML": ("HTML", "E34F26", "html5", "white"),
    "CSS": ("CSS", "663399", "css", "white"),
    "Vue": ("Vue", "4FC08D", "vuedotjs", "white"),
    "Shell": ("Shell", "4EAA25", "gnubash", "white"),
    "Dockerfile": ("Docker", "2496ED", "docker", "white"),
    "Ansible": ("Ansible", "EE0000", "ansible", "white"),
    "HCL": ("Terraform", "7B42BC", "terraform", "white"),
}


def fetch(url, token=None):
    request = urllib.request.Request(url, headers={"User-Agent": "update-repos"})
    if token:
        request.add_header("Authorization", f"Bearer {token}")
        request.add_header("Accept", "application/vnd.github+json")
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8")


def parse_list(text):
    """Return [(section, [owner/repo, ...])], without the hidden repositories."""
    sections = [("other", [])]
    for line in text.splitlines():
        name, _, comment = (part.strip() for part in line.partition("#"))
        if not name:
            if comment:
                sections.append((comment, []))
        elif comment != "hide":
            name = name.removeprefix("https://github.com/").removesuffix(".git")
            sections[-1][1].append(name)
    return sections


def get_repo(name, token):
    """Return the API data, or None when the repository is not publicly visible."""
    try:
        data = json.loads(fetch(f"https://api.github.com/repos/{name}", token))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise  # Never rewrite the README from partial data
    return None if data["private"] else data


def language_badge(language):
    if not language or language == "other":
        return "![](https://img.shields.io/badge/-other-lightgrey?style=flat-square)"
    if language not in BADGES:
        label = quote(language.replace("-", "--").replace("_", "__"), safe="")
        return f"![](https://img.shields.io/badge/-{label}-lightgrey?style=flat-square)"
    label, color, logo, logo_color = BADGES[language]
    return (f"![](https://img.shields.io/badge/-{label}-{color}"
            f"?style=flat-square&logo={logo}&logoColor={logo_color})")


def row(full_name, data, override):
    description = override.get("description") or (data or {}).get("description") or ""
    description = html.escape(" ".join(description.split()), quote=False).replace("|", "\\|")
    language = override.get("language") or (data or {}).get("language")
    if data:
        updated = f"https://img.shields.io/github/last-commit/{full_name}?style=flat-square&label="
    else:
        updated = "https://img.shields.io/badge/-private-lightgrey?style=flat-square"
    short = full_name.split("/")[1]
    return (f"| [{short}](https://github.com/{full_name}) | {description} "
            f"| {language_badge(language)} | ![]({updated}) |")


def render(sections, config, token):
    blocks = []
    for section, names in sections:
        rows = []
        for name in names:
            override = config["repos"].get(name.split("/")[1], {})
            data = get_repo(name, token)
            if data is None and not override.get("private"):
                print(f"::notice::Skipped (not public): {name}")
                continue
            if data:
                print(f"{name} | {data['language']} | {data['description']}")
                if not (override.get("description") or data["description"]):
                    print(f"::warning::No description: {name}")
            rows.append(row(name, data, override))
        if rows:
            title = html.escape(config["sections"].get(section, section.capitalize()), quote=False)
            blocks.append("\n".join([
                "<details open>", f"<summary><b>{title}</b></summary>", "", "<br />", "",
                "| Repository | About | Language | Updated |", "|---|---|---|---|",
                *rows, "", "</details>"]))
    if not blocks:
        sys.exit("No repositories to list; README.md was left unchanged")
    return "\n".join(blocks)


def main():
    config = json.loads((ROOT / "repos.json").read_text(encoding="utf-8"))
    readme = ROOT / "README.md"
    text = readme.read_text(encoding="utf-8")
    if text.count(START) != 1 or text.count(END) != 1:
        sys.exit("README.md must contain each repos marker exactly once")
    body = render(parse_list(fetch(LIST_URL)), config, os.environ.get("GITHUB_TOKEN"))
    pattern = re.escape(START) + ".*?" + re.escape(END)
    new = re.sub(pattern, lambda _: f"{START}\n{body}\n{END}", text, flags=re.S)
    readme.write_text(new, encoding="utf-8")


if __name__ == "__main__":
    main()

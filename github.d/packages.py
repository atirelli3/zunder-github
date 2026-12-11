# github packages: GitHub Packages (6 types) normalisation, rows, versions drill-down. REST-only, user-scoped
# (Raycast's own "My Packages" is a viewer-level list, not org-wide); download-count HTML scraping is menu-bar-only
# in Raycast and dropped here (fragile, no equivalent surface in this plugin).
import shlex
import urllib.parse

import core as C

MAX_PACKAGES, PER_PAGE = 100, 100
PACKAGE_TYPES = ("container", "npm", "maven", "docker", "nuget", "rubygems")
TYPE_TITLE = {"container": "Container", "npm": "npm", "maven": "Maven", "docker": "Docker", "nuget": "NuGet", "rubygems": "RubyGems"}
# nf-oct codepoint from Nerd Fonts' glyphnames.json (Supplementary PUA-A, drift-checked against upstream) — one
# glyph for all 6 types: this plugin's row schema has no color field, so Raycast's per-type color coding can't be
# replicated, and six guessed codepoints for a distinction we can't actually render would be dishonest detail.
G_PACKAGE = chr(0xF487)  # oct-package


# ═══ normalise a REST package object (GET /user/packages) — GitHub's own package_type field names the type
def norm(raw):
    if not isinstance(raw, dict) or not raw.get("name") or not raw.get("html_url") or raw.get("package_type") not in PACKAGE_TYPES:
        raise C.GitHubError("unexpected answer from GitHub")
    repo = raw.get("repository") if isinstance(raw.get("repository"), dict) else None
    return {"type": raw["package_type"], "name": raw["name"], "private": raw.get("visibility") == "private",
            "version_count": raw.get("version_count"), "url": raw["html_url"],
            "repo": (repo or {}).get("full_name") or "", "repo_url": (repo or {}).get("html_url") or "",
            "created": C.parse_iso(raw.get("created_at")), "updated": C.parse_iso(raw.get("updated_at"))}
def norm_version(raw):
    if not isinstance(raw, dict) or not raw.get("name"): raise C.GitHubError("unexpected answer from GitHub")
    meta = raw.get("metadata") if isinstance(raw.get("metadata"), dict) else {}
    tags = ((meta.get("container") or {}).get("tags")) or ((meta.get("docker") or {}).get("tag")) or []
    return {"name": raw["name"], "tags": [t for t in tags if isinstance(t, str)], "url": raw.get("html_url") or "",
            "created": C.parse_iso(raw.get("created_at"))}


# ═══ rows (matches Raycast's PackageListItem/PackageVersions action sets, minus per-type color and download counts)
def actions_of(item):
    out = [{"title": "Show Versions", "fill": f"github package versions {item['type']}:{item['name']} "}]
    if item["repo_url"]: out.append({"title": "Open Repository", "run": "xdg-open " + shlex.quote(item["repo_url"])})
    out += [{"title": "Copy Name", "copy": item["name"]}, {"title": "Copy URL", "copy": item["url"]}]
    return out
def row(item, now=None):
    sub = item["repo"] or TYPE_TITLE.get(item["type"], item["type"])
    preview = [f"{'Private' if item['private'] else 'Public'} package"]
    if item["version_count"] is not None: preview.append(f"{item['version_count']} version(s)")
    return C.R(item["name"], sub, {"run": "xdg-open " + shlex.quote(item["url"])},
               TYPE_TITLE.get(item["type"], item["type"]), G_PACKAGE, actions_of(item), preview="\n".join(preview))
def version_row(item, fallback_url, now=None):
    url = item["url"] or fallback_url
    actions = [{"title": "Copy Version Name", "copy": item["name"]}, {"title": "Copy Version URL", "copy": url}]
    return C.R(item["name"], ", ".join(item["tags"]), {"run": "xdg-open " + shlex.quote(url)}, C.age(item["created"], now), G_PACKAGE, actions)


# ═══ "my" packages (all 6 types, partial-failure tolerant — one type missing read:packages doesn't hide the rest).
# Each type is cached under its OWN key: C.cached() only ever persists a *successful* fetch() result (it has no
# try/except of its own), so caching per-type, not as one six-type blob, keeps a transient failure (rate limit,
# a revoked token, a one-off 403) from ever being written to disk and then replayed as "fact" for the rest of the
# 5-minute TTL — a real bug caught in review, where the first version cached the WHOLE sweep including failures.
def fetch_type(ptype):
    def go():
        data = C.rest("GET", "/user/packages", {"package_type": ptype, "per_page": PER_PAGE})
        if not isinstance(data, list): raise C.GitHubError("unexpected answer from GitHub")
        return data
    return C.cached(C.cache_key("packages", ptype), go)
def fetch_my():
    items, failed, skipped = [], {}, 0
    for ptype in PACKAGE_TYPES:
        # BadToken/RateLimited apply to every type identically, so either one stops the sweep early — trying the
        # remaining types would just repeat the same failure for no benefit.
        try: data = fetch_type(ptype)
        except C.BadToken as e:
            failed[ptype] = {"kind": "bad_token", "message": str(e)}
            break
        except C.RateLimited as e:
            failed[ptype] = {"kind": "rate_limited", "message": str(e)}
            break
        except C.GitHubError as e:
            failed[ptype] = {"kind": "error", "message": str(e)}
            continue
        for p in data:
            # one malformed package must not discard every OTHER package already fetched for this (or any) type
            try: items.append(norm(p))
            except C.GitHubError: skipped += 1
    return items, failed, skipped
def fetch_one(pkg_type, name):
    return norm(C.rest("GET", f"/user/packages/{pkg_type}/{urllib.parse.quote(name, safe='')}"))
def fetch_versions(pkg_type, name):
    def go():
        data = C.rest("GET", f"/user/packages/{pkg_type}/{urllib.parse.quote(name, safe='')}/versions", {"per_page": PER_PAGE})
        if not isinstance(data, list): raise C.GitHubError("unexpected answer from GitHub")
        return data
    return [norm_version(v) for v in C.cached(C.cache_key("package-versions", pkg_type, name), go)]
def filter_local(items, words):
    words = [w.lower() for w in words if w]
    if not words: return items
    def hay(i): return " ".join([i["name"], i["repo"], i["type"]]).lower()
    return [i for i in items if all(w in hay(i) for w in words)]

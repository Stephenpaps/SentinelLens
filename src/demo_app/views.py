"""Server-rendered HTML pages for the independent synthetic demo application."""

from __future__ import annotations

from html import escape

from src.demo_app.data import (
    MAX_BIO_LENGTH,
    MAX_DISPLAY_NAME_LENGTH,
    MAX_SEARCH_QUERY_LENGTH,
    SyntheticAccount,
    SyntheticCatalogItem,
)

_STYLE = """
body { font-family: system-ui, sans-serif; margin: 0; background: #f5f7fa;
       color: #1f2933; }
header { background: #102a43; color: #ffffff; padding: 1rem 1.5rem; }
header h1 { margin: 0; font-size: 1.25rem; }
nav { display: flex; gap: 1rem; align-items: center; margin-top: 0.75rem;
      flex-wrap: wrap; }
nav a { color: #d9e2ec; }
nav form { margin: 0; }
main { max-width: 760px; margin: 1.5rem auto; padding: 0 1rem; }
section.card { background: #ffffff; border: 1px solid #d9e2ec;
               border-radius: 6px; padding: 1.25rem; margin-bottom: 1rem; }
input, textarea, button { font: inherit; padding: 0.45rem 0.6rem; }
input, textarea { width: 100%; box-sizing: border-box; margin-top: 0.25rem; }
textarea { min-height: 5rem; }
button { cursor: pointer; }
.error { color: #9b1c1c; background: #fde8e8; padding: 0.65rem;
         border-radius: 4px; }
.success { color: #03543f; background: #def7ec; padding: 0.65rem;
           border-radius: 4px; }
.notice { color: #334e68; background: #e6f0fa; padding: 0.65rem;
          border-radius: 4px; }
dl { display: grid; grid-template-columns: max-content 1fr; gap: 0.4rem 1rem; }
dt { font-weight: 600; }
ul.results { list-style: none; padding: 0; }
ul.results li { background: #ffffff; border: 1px solid #d9e2ec;
                border-radius: 6px; padding: 0.9rem; margin-bottom: 0.75rem; }
footer { max-width: 760px; margin: 2rem auto; padding: 0 1rem; color: #52606d;
         font-size: 0.875rem; }
"""


def _document(
    *,
    title: str,
    body: str,
    account: SyntheticAccount | None = None,
    csrf_token: str | None = None,
) -> str:
    nav = ""
    if account is not None and csrf_token is not None:
        nav = (
            "<nav aria-label=\"Demo navigation\">"
            "<a href=\"/dashboard\">Dashboard</a>"
            "<a href=\"/search\">Search</a>"
            "<a href=\"/profile\">Profile</a>"
            "<form method=\"post\" action=\"/logout\">"
            f"<input type=\"hidden\" name=\"csrf_token\" value=\"{escape(csrf_token, quote=True)}\">"
            "<button type=\"submit\">Log out</button></form></nav>"
        )
    return (
        "<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        f"<title>{escape(title)} - Synthetic Demo</title>"
        f"<style>{_STYLE}</style></head><body>"
        f"<header><h1>SentinelLens Synthetic Demo</h1>{nav}</header>"
        f"<main>{body}</main>"
        "<footer>Fictional accounts and content for local-only demo workflows. "
        "No real user data is used.</footer></body></html>"
    )


def _message(kind: str, text: str | None) -> str:
    if not text:
        return ""
    return f"<p class=\"{kind}\" role=\"alert\">{escape(text)}</p>"


def render_login_page(
    *,
    username: str = "",
    error: str | None = None,
    notice: str | None = None,
) -> str:
    body = (
        "<section class=\"card\"><h2>Sign in</h2>"
        f"{_message('notice', notice)}{_message('error', error)}"
        "<form method=\"post\" action=\"/login\">"
        "<label for=\"username\">Username</label>"
        f"<input id=\"username\" name=\"username\" type=\"text\" value=\"{escape(username, quote=True)}\" "
        "autocomplete=\"username\" required>"
        "<p><label for=\"password\">Password</label>"
        "<input id=\"password\" name=\"password\" type=\"password\" "
        "autocomplete=\"current-password\" required></p>"
        "<button type=\"submit\">Sign in</button></form></section>"
    )
    return _document(title="Sign in", body=body)


def render_dashboard_page(
    account: SyntheticAccount,
    catalog_count: int,
    csrf_token: str,
) -> str:
    body = (
        "<section class=\"card\"><h2>Dashboard</h2>"
        f"<p>Welcome, <strong>{escape(account.display_name)}</strong>.</p>"
        "<dl>"
        f"<dt>Username</dt><dd>{escape(account.username)}</dd>"
        f"<dt>Role</dt><dd>{escape(account.role)}</dd>"
        f"<dt>Team</dt><dd>{escape(account.team)}</dd>"
        f"<dt>Synthetic articles</dt><dd>{catalog_count}</dd>"
        "</dl>"
        "<p><a href=\"/search\">Search the synthetic knowledge base</a> or "
        "<a href=\"/profile\">update your demo profile</a>.</p></section>"
    )
    return _document(
        title="Dashboard",
        body=body,
        account=account,
        csrf_token=csrf_token,
    )


def render_profile_page(
    account: SyntheticAccount,
    csrf_token: str,
    *,
    display_name: str | None = None,
    bio: str | None = None,
    error: str | None = None,
    success: str | None = None,
) -> str:
    shown_name = account.display_name if display_name is None else display_name
    shown_bio = account.bio if bio is None else bio
    body = (
        "<section class=\"card\"><h2>Profile</h2>"
        f"{_message('success', success)}{_message('error', error)}"
        "<dl>"
        f"<dt>Username</dt><dd>{escape(account.username)}</dd>"
        f"<dt>Account ID</dt><dd>{escape(account.account_id)}</dd>"
        f"<dt>Role</dt><dd>{escape(account.role)}</dd>"
        f"<dt>Team</dt><dd>{escape(account.team)}</dd>"
        f"<dt>Email</dt><dd>{escape(account.email)}</dd>"
        "</dl>"
        "<form method=\"post\" action=\"/profile\">"
        f"<input type=\"hidden\" name=\"csrf_token\" value=\"{escape(csrf_token, quote=True)}\">"
        "<p><label for=\"display_name\">Display name</label>"
        f"<input id=\"display_name\" name=\"display_name\" type=\"text\" maxlength=\"{MAX_DISPLAY_NAME_LENGTH}\" "
        f"value=\"{escape(shown_name, quote=True)}\" required></p>"
        "<p><label for=\"bio\">Bio</label>"
        f"<textarea id=\"bio\" name=\"bio\" maxlength=\"{MAX_BIO_LENGTH}\">{escape(shown_bio)}</textarea></p>"
        "<button type=\"submit\">Save profile</button></form></section>"
    )
    return _document(
        title="Profile",
        body=body,
        account=account,
        csrf_token=csrf_token,
    )


def render_search_page(
    account: SyntheticAccount,
    csrf_token: str,
    *,
    query: str = "",
    results: tuple[SyntheticCatalogItem, ...] | None = None,
    error: str | None = None,
) -> str:
    result_html = ""
    if results is not None:
        if not results:
            result_html = "<p class=\"notice\">No synthetic articles matched your search.</p>"
        else:
            result_html = "<ul class=\"results\">" + "".join(
                (
                    f"<li><strong>{escape(item.title)}</strong> "
                    f"<span>({escape(item.category)}, {escape(item.item_id)})</span>"
                    f"<p>{escape(item.summary)}</p></li>"
                )
                for item in results
            ) + "</ul>"
    body = (
        "<section class=\"card\"><h2>Search</h2>"
        f"{_message('error', error)}"
        "<form method=\"get\" action=\"/search\">"
        "<label for=\"q\">Search synthetic knowledge base</label>"
        f"<input id=\"q\" name=\"q\" type=\"search\" maxlength=\"{MAX_SEARCH_QUERY_LENGTH}\" "
        f"value=\"{escape(query, quote=True)}\">"
        "<p><button type=\"submit\">Search</button></p></form>"
        f"{result_html}</section>"
    )
    return _document(
        title="Search",
        body=body,
        account=account,
        csrf_token=csrf_token,
    )


def render_not_found_page() -> str:
    body = (
        "<section class=\"card\"><h2>Page not found</h2>"
        "<p>The requested local demo page does not exist.</p>"
        "<p><a href=\"/dashboard\">Return to the dashboard</a></p></section>"
    )
    return _document(title="Not found", body=body)


def render_error_page(
    title: str = "Something went wrong",
    message: str = (
        "The local demo could not process that request. No sensitive details "
        "are shown or recorded."
    ),
) -> str:
    body = (
        f"<section class=\"card\"><h2>{escape(title)}</h2>"
        f"<p>{escape(message)}</p>"
        "<p><a href=\"/\">Return home</a></p></section>"
    )
    return _document(title=title, body=body)


__all__ = [
    "render_dashboard_page",
    "render_error_page",
    "render_login_page",
    "render_not_found_page",
    "render_profile_page",
    "render_search_page",
]

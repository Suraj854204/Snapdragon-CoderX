"""Module 8: local review dashboard at /dashboard (token protected)."""
from html import escape
from typing import Optional

from fastapi import APIRouter, Header, HTTPException, Query
from fastapi.responses import HTMLResponse, PlainTextResponse

import access
import history
import metrics

router = APIRouter()


def _require(token: Optional[str]) -> None:
    if not access.identify(token or ""):
        raise HTTPException(401, "Invalid or missing token")


@router.get("/metrics", response_class=PlainTextResponse)
def prometheus(authorization: str = Header(""), x_coderx_token: str = Header("")):
    token = x_coderx_token or authorization.removeprefix("Bearer ")
    _require(token)
    if access.identify(token)[1] != "admin":
        raise HTTPException(403, "Admin role required")
    return metrics.render()


@router.get("/api/history")
def api_history(token: str = Query(""), x_coderx_token: str = Header("")):
    _require(x_coderx_token or token)
    return {"stats": history.stats(), "findings": history.rows()}


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard(token: str = Query("")):
    _require(token)
    stats = history.stats()
    summary = " | ".join(f"{escape(str(k))}: {v}" for group in ("by_severity", "by_status")
                         for k, v in stats[group].items()) or "No reviews yet"
    body = "".join(
        "<tr>" + "".join(f"<td>{escape(str(r[c]))}</td>"
                         for c in ("severity", "status", "file", "line", "description")) + "</tr>"
        for r in history.rows())
    html = ("<!doctype html><meta charset=utf-8><title>CoderX dashboard</title>"
            "<style>body{font-family:system-ui;margin:2rem}td,th{border:1px solid #ccc;padding:6px}"
            "table{border-collapse:collapse;width:100%}</style>"
            f"<h1>CoderX review history</h1><p>{summary}</p>"
            f"<table><tr><th>Severity<th>Status<th>File<th>Line<th>Description</tr>{body}</table>")
    return HTMLResponse(html, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})

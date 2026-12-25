"""Real-AI battery: creates one project per case through the API and stores what a teacher would receive.

Usage: python scripts/quality/run.py LABEL [case-id ...]   (local API with included AI enabled)
"""
import concurrent.futures as cf, json, os, pathlib, secrets, subprocess, sys, time
import httpx

HERE = pathlib.Path(__file__).resolve().parent
API = HERE.parent.parent / "apps/api"
OUT = pathlib.Path(os.environ.get("EDUCREA_QUALITY_OUT", "/tmp/educrea-quality")) / sys.argv[1]
URL = os.environ.get("EDUCREA_QUALITY_URL", "http://127.0.0.1:8021/api")
RESULT = {"infografia": "infografia.html", "ficha": "ficha.md", "calculo": "ficha.md"}


def run(case):
    out = {"id": case["id"], "ok": False}
    client = httpx.Client(base_url=URL, timeout=300)
    email = f"quality.{secrets.token_hex(4)}@example.com"
    session = client.post("/auth/register", json={"email": email, "password": secrets.token_urlsafe(20)}).json()
    client.headers["X-CSRF-Token"] = session["csrf_token"]
    subprocess.run([API / ".venv/bin/python", "-m", "educrea_api.services.ai.access", "grant", "--email", email],
                   cwd=API, check=True, capture_output=True)
    brief = {"accessibility": {}, **case["brief"]}
    pid = client.post("/projects", json={"title": brief["title"]}).json()["id"]
    if case.get("template"):
        response = client.post(f"/projects/{pid}/template", json={"template": case["template"], "brief": brief})
    else:
        response = client.post(f"/projects/{pid}/files", json={"path": "activity.json",
                               "content": json.dumps({**brief, "kind": case["kind"]}, ensure_ascii=False)})
    response.raise_for_status()
    started = time.time()
    if case.get("kind") == "situacion":  # same path as the teacher button: section by section
        with client.stream("POST", f"/projects/{pid}/ai/sections/stream", json={}) as stream:
            events = [line for line in stream.iter_lines() if line.strip()]
        out["status"], last = stream.status_code, events[-1][:600] if events else ""
        out["last_event"] = last
        if events and '"changes"' in events[-1]:
            body = json.loads(events[-1].removeprefix("data: "))
            out.update(state=body["status"], problems=(body.get("grounding") or {}).get("template_problems"),
                       proposal={c["path"]: c["after_content"] for c in body["changes"]})
    else:
        response = client.post(f"/projects/{pid}/ai/from-brief")
        out["status"] = response.status_code
        body = response.json()
        if response.status_code != 201:
            out["error"] = body.get("detail")
        else:
            out.update(state=body["status"], problems=(body.get("grounding") or {}).get("template_problems"),
                       proposal={c["path"]: c["after_content"] for c in body["changes"]})
    out["seconds"] = round(time.time() - started, 1)
    files = {f["path"]: client.get(f"/projects/{pid}/files/{f['id']}").json()["content"]
             for f in client.get(f"/projects/{pid}/files").json()}
    out["files"] = {**files, **out.pop("proposal", {})}
    out["ok"] = out["status"] in (200, 201) and out.get("state") == "applied"
    out["project"] = pid
    (OUT / f"{case['id']}.json").write_text(json.dumps({**out, "case": case}, ensure_ascii=False, indent=1))
    return out


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    cases = [c for c in json.loads((HERE / "cases.json").read_text()) if len(sys.argv) < 3 or c["id"] in sys.argv[2:]]
    with cf.ThreadPoolExecutor(6) as pool:
        futures = {pool.submit(run, c): c["id"] for c in cases}
        for f in cf.as_completed(futures):
            try:
                r = f.result(); print(f"{r['id']:20} {'OK ' if r['ok'] else 'NO '} {r['seconds']:6}s {r.get('error') or r.get('problems') or ''}", flush=True)
            except Exception as exc:
                print(f"{futures[f]:20} EXC {type(exc).__name__}: {str(exc)[:200]}", flush=True)

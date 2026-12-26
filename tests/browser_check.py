"""Optional web simulation. Run python tests/browser_check.py --capture FOLDER,
then run python browser_check.py from that folder on a host with Playwright and Edge.
The browser is offline. All API responses come from the simulated example board.
"""
import json
from pathlib import Path
import shutil
import sys


def capture(folder):
    from fastapi.testclient import TestClient

    from conftest import EXAMPLE, Rig, confirm_example, wait_for
    from yy1.api import create_app
    from yy1.setup import Setup

    folder.mkdir(exist_ok=True, parents=True)
    rig = Rig(speed=5000, caps=("stop", "upcam", "downcam"), stock_camera=True).ready()
    rig.cfg.pin1["LGA-NRF9151"] = (-5, 4)  # test data only
    rig.machine.setup = Setup(rig.cfg)
    token = "simulation-token"
    app = create_app(rig.machine, token)
    try:
        with TestClient(app, headers={"Authorization": "Bearer " + token}) as client:
            job = app.state.jobs.load("Board A", EXAMPLE)
            confirm_example(app.state.loading)
            app.state.jobs.start(job.id)
            assert wait_for(lambda: job.state == "done"), job.reason
            routes = ["status", "jobs/1", "loading", "measurements", "setup", "events"]
            data = {key: client.get("/api/" + key).raise_for_status().json() for key in routes}
            (folder / "demo.json").write_text(json.dumps(data))
    finally:
        rig.machine.close()
    shutil.copy(Path(__file__).parents[1] / "yy1/page.html", folder)
    shutil.copy(__file__, folder)


def check(browser, width):
    data = json.loads(Path("demo.json").read_text())
    errors, posts = [], []

    def serve(route):
        url = route.request.url.split("?")[0]
        key = url.split("/api/")[-1]
        if route.request.method == "POST":
            posts.append(key)
            if key == "jobs/2/select":
                data["status"]["next_job"] = 2
                return route.fulfill(json={})
        elif key in data:
            return route.fulfill(json=data[key])
        elif url == "http://yy1.test/":
            return route.fulfill(path="page.html", content_type="text/html")
        route.abort()

    page = browser.new_page(viewport={"width": width, "height": 900})
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.route("**/*", serve)
    page.set_default_timeout(6000)
    page.goto("http://yy1.test/")
    page.fill("#token", "test")
    page.click("#save")
    page.wait_for_selector("#tabs .now")
    page.click('#tabs [data-to="place"]')
    page.click("#preview summary")
    page.fill("#searchpart", "U1")
    page.wait_for_selector("#boardmap circle")
    assert "Pin 1 marked" in page.inner_text("#mapinfo")
    page.fill("#searchpart", "R2")
    assert "Skipped" in page.inner_text("#mapinfo")
    page.click("#cameraReview summary")
    page.wait_for_selector(".reading")
    assert page.locator(".reading").count() == 3
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.click('[data-to="machine"]')
    page.wait_for_selector("#geometry dt")
    page.click('#tabs [data-to="place"]')
    assert not posts

    status = data["status"]
    job = status["jobs"][0]
    job.update(state="running")
    status["jobs"].append(dict(job, id=2, name="Other", state="paused"))
    page.wait_for_selector("#go:text('Pause')")
    assert page.locator("#waiting li").count() == 2
    page.click("#waiting button:visible:text('Run next')")
    page.wait_for_selector("#waiting button:text('Selected next')")
    assert page.inner_text("#jobname") == "Board A"
    assert page.locator("#homeb").is_disabled() and page.locator("#stop").is_enabled()
    job.update(state="paused", problem="save", save_pending=True)
    page.wait_for_selector("#retry:text('Retry save')")
    assert page.locator("#end").is_hidden()
    job.update(problem=None, save_pending=False)
    status["readiness"]["errors"] = ["screen 0.8 (need 0.10)"]
    page.wait_for_selector("#go:disabled")
    assert page.locator("#stop").is_enabled()
    assert posts == ["jobs/2/select"]
    assert not errors, errors
    page.close()
    print(width, "px passed")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--capture"]:
        capture(Path(sys.argv[2]))
    else:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            for width in (390, 1280):
                check(browser, width)
            browser.close()

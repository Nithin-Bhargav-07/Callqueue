"""Optional browser acceptance test: pip install playwright; playwright install chromium.
Run npm run build in frontend first. Uses only an isolated temporary SQLite database."""

import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def run():
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        origin = f"http://127.0.0.1:{port}"
        env = {
            **os.environ,
            "APP_PIN": "731924",
            "SESSION_SECRET": "ephemeral-browser-test-secret-123456789",
            "DATABASE_URL": f"sqlite:///{tmp}/browser.db",
            "AI_MODE": "mock",
            "APP_ORIGIN": origin,
            "SECURE_COOKIE": "false",
        }
        server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:create_app",
                "--factory",
                "--app-dir",
                "backend",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            cwd=ROOT,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            with httpx.Client(trust_env=False) as client:
                for _ in range(60):
                    try:
                        if client.get(origin + "/health", timeout=1).status_code == 200:
                            break
                    except httpx.HTTPError:
                        time.sleep(0.2)
                else:
                    raise RuntimeError("Local test server did not start")
            with sync_playwright() as p:
                executable = os.getenv("BROWSER_EXECUTABLE")
                args = (
                    [
                        "--no-sandbox",
                        "--disable-dev-shm-usage",
                        "--single-process",
                        "--no-zygote",
                        "--disable-gpu",
                    ]
                    if executable
                    else []
                )
                browser = p.chromium.launch(
                    executable_path=executable, headless=True, args=args
                )
                context = browser.new_context(
                    viewport={"width": 1440, "height": 1000}, device_scale_factor=1
                )
                page = context.new_page()
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                screenshot_dir = os.getenv("SCREENSHOT_DIR")

                def screenshot(name):
                    if screenshot_dir:
                        Path(screenshot_dir).mkdir(parents=True, exist_ok=True)
                        page.screenshot(
                            path=str(Path(screenshot_dir) / name), full_page=True
                        )

                page.goto(origin)
                expect(page.get_by_label("Access PIN")).to_be_visible()
                screenshot("login.png")
                page.get_by_label("Access PIN").fill(env["APP_PIN"])
                page.get_by_label("Access PIN").press("Enter")
                expect(
                    page.get_by_role("heading", name="Today's call queue")
                ).to_be_visible()
                expect(
                    page.get_by_role("button", name="Arun Kumar", exact=True)
                ).to_be_visible()
                expect(page.get_by_text("Priority #1", exact=True)).to_be_visible()
                expect(
                    page.get_by_role("button", name="Save call", exact=True)
                ).to_be_disabled()
                screenshot("dashboard.png")
                assert page.evaluate(
                    "document.documentElement.scrollHeight > window.innerHeight"
                )
                page.evaluate(
                    "window.scrollTo(0, document.documentElement.scrollHeight)"
                )
                assert page.evaluate("window.scrollY > 0")
                print("PASS login, seeded queue and overdue priority")

                queue = page.get_by_role("region", name="Lead list")
                workspace = page.get_by_role("region", name="Selected lead workspace")
                rows = queue.locator("tbody tr")
                assert rows.count() > 9
                scroll = queue.locator(".table-scroll")
                assert scroll.evaluate("el => el.scrollHeight > el.clientHeight")
                scroll.evaluate("el => { el.scrollTop = el.scrollHeight; }")
                assert scroll.evaluate("el => el.scrollTop > 0")
                scroll.evaluate("el => { el.scrollTop = 0; }")
                for width, height in [
                    (1920, 1080),
                    (1440, 900),
                    (1280, 800),
                    (390, 844),
                ]:
                    page.set_viewport_size({"width": width, "height": height})
                    page.evaluate("window.scrollTo(0, 0)")
                    assert page.evaluate(
                        "document.documentElement.scrollWidth <= innerWidth + 1"
                    )
                    q, w = queue.bounding_box(), workspace.bounding_box()
                    if width > 990:
                        assert abs(q["y"] - w["y"]) < 1
                        assert abs(q["height"] - w["height"]) < 160
                        assert w["x"] > q["x"] + q["width"]
                    else:
                        assert w["y"] >= q["y"] + q["height"]
                    assert (
                        workspace.evaluate("el => getComputedStyle(el).overflowY")
                        == "visible"
                    )
                    screenshot(f"layout-{width}.png")
                page.set_viewport_size({"width": 1440, "height": 900})
                print("PASS separate cards, queue scrolling and responsive layouts")

                page.get_by_role("button", name="No answer", exact=True).click()
                page.get_by_label("Call notes").fill(
                    "The customer said he is not interested. "
                    + "Fictional conversation details for review. " * 30
                )
                page.get_by_label("Call notes").evaluate(
                    "el => { el.style.height = '200px'; }"
                )
                expect(
                    page.get_by_text(
                        "These notes may describe a conversation.", exact=False
                    )
                ).to_be_visible()
                requests = []

                def respond_once(route):
                    requests.append(route.request.post_data_json)
                    route.fulfill(
                        json={
                            "summary": "Customer is not interested.",
                            "interest_level": "COLD",
                            "suggested_action": None,
                            "follow_up_at": None,
                            "follow_up_evidence": None,
                            "source": "mock",
                        }
                    )

                page.route("**/api/ai/suggestions", respond_once)
                page.get_by_role("button", name="Suggest with mock AI").evaluate(
                    "button => { button.click(); button.click(); }"
                )
                expect(page.get_by_text("Review suggestion")).to_be_visible()
                assert len(requests) == 1
                expect(
                    page.get_by_role("button", name="No answer", exact=True)
                ).to_have_attribute("aria-pressed", "true")
                page.unroute("**/api/ai/suggestions", respond_once)
                for width, height in [
                    (1920, 1080),
                    (1440, 900),
                    (1280, 800),
                    (390, 844),
                ]:
                    page.set_viewport_size({"width": width, "height": height})
                    assert page.evaluate(
                        "document.documentElement.scrollWidth <= innerWidth + 1"
                    )
                    expect(
                        page.get_by_text(
                            "These notes may describe a conversation.", exact=False
                        )
                    ).to_be_visible()
                    expect(page.get_by_text("Review suggestion")).to_be_visible()
                    save_button = page.get_by_role(
                        "button", name="Save call", exact=True
                    )
                    save_button.scroll_into_view_if_needed()
                    assert save_button.evaluate(
                        "el => { const r = el.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; }"
                    )
                    screenshot(f"expanded-{width}.png")
                    page.get_by_role("button", name="Call history", exact=False).click()
                    expect(page.locator(".history-entry").first).to_be_visible()
                    assert page.evaluate(
                        "document.documentElement.scrollWidth <= innerWidth + 1"
                    )
                    page.get_by_role("button", name="Log call", exact=True).click()
                page.set_viewport_size({"width": 1440, "height": 900})
                page.get_by_label("Follow-up", exact=False).fill("2020-01-01T10:00")
                page.get_by_role("button", name="Save call", exact=True).click()
                expect(
                    page.get_by_text("Select a future follow-up time.")
                ).to_be_visible()
                page.get_by_label("Follow-up", exact=False).fill("")
                print(
                    "PASS expanded notes, suggestion, warning, history and duplicate-click guard"
                )

                page.get_by_role("button", name="Call back", exact=True).click()
                page.get_by_label("Call notes").fill(
                    "Customer interested. Call tomorrow at 10 AM."
                )
                page.get_by_role("button", name="Suggest with mock AI").click()
                expect(page.get_by_text("Review suggestion")).to_be_visible()
                screenshot("ai-review.png")
                page.get_by_role("button", name="Apply to editable fields").click()
                page.get_by_label("Interest", exact=True).select_option("WARM")
                page.get_by_role("button", name="Save call", exact=True).click()
                expect(
                    page.get_by_text("Call saved. The queue has been updated.")
                ).to_be_visible()
                page.get_by_role("button", name="Call history", exact=False).click()
                expect(
                    page.get_by_text(
                        "Customer interested. Call tomorrow at 10 AM.", exact=True
                    )
                ).to_be_visible()
                print("PASS AI review, correction, save and persisted history")

                page.get_by_role("button", name="Priya Sharma", exact=True).click()
                page.get_by_role("button", name="Not interested", exact=True).click()
                page.get_by_label("Call notes").fill(
                    "Customer not interested in further contact."
                )
                page.get_by_role("button", name="Save call", exact=True).click()
                expect(
                    page.get_by_text("This lead is excluded.", exact=False)
                ).to_be_visible()
                page.get_by_role("navigation", name="Main navigation").get_by_role(
                    "button", name="Do not contact"
                ).click()
                expect(
                    page.get_by_role("button", name="Priya Sharma", exact=True)
                ).to_be_visible()
                print("PASS not-interested lead removed from call queue")

                page.get_by_role("navigation", name="Main navigation").get_by_role(
                    "button", name="Call queue"
                ).click()
                page.get_by_role("button", name="Rahul Reddy", exact=True).click()
                page.get_by_role("button", name="Call back", exact=True).click()
                page.get_by_label("Call notes").fill(
                    "Please call later; exact time not agreed."
                )
                page.reload()
                expect(
                    page.get_by_role("button", name="Rahul Reddy", exact=True)
                ).to_be_visible()
                page.get_by_role("button", name="Rahul Reddy", exact=True).click()
                expect(page.get_by_label("Call notes")).to_have_value(
                    "Please call later; exact time not agreed."
                )
                page.get_by_text("AI test controls", exact=True).click()
                page.get_by_label("Simulate API failure").check()
                page.get_by_role("button", name="Suggest with mock AI").click()
                expect(
                    page.get_by_text("Simulated AI outage.", exact=False)
                ).to_be_visible()
                expect(page.get_by_label("Call notes")).to_have_value(
                    "Please call later; exact time not agreed."
                )
                page.get_by_role("button", name="Save call", exact=True).click()
                expect(
                    page.get_by_text("Call saved. The queue has been updated.")
                ).to_be_visible()
                page.reload()
                expect(
                    page.get_by_role("button", name="Rahul Reddy", exact=True)
                ).to_be_visible()
                page.get_by_role("button", name="Rahul Reddy", exact=True).click()
                page.get_by_role("button", name="Call history", exact=False).click()
                expect(
                    page.get_by_text(
                        "Please call later; exact time not agreed.", exact=True
                    )
                ).to_be_visible()
                print("PASS draft refresh, AI failure, manual save, persisted history")

                second = context.new_page()
                second.goto(origin)
                expect(
                    second.get_by_role("button", name="Divya Nair", exact=True)
                ).to_be_visible()
                for tab in (page, second):
                    tab.get_by_role("button", name="Divya Nair", exact=True).click()
                    tab.get_by_role("button", name="Answered", exact=True).click()
                page.get_by_label("Call notes").fill("First tab's notes.")
                second.get_by_label("Call notes").fill("Second tab's unsaved notes.")
                page.get_by_role("button", name="Save call", exact=True).click()
                expect(
                    page.get_by_text("Call saved. The queue has been updated.")
                ).to_be_visible()
                second.get_by_role("button", name="Save call", exact=True).click()
                expect(
                    second.get_by_text("Lead changed elsewhere.", exact=False)
                ).to_be_visible()
                expect(second.get_by_label("Call notes")).to_have_value(
                    "Second tab's unsaved notes."
                )
                second.close()
                print("PASS multi-tab conflict preserves draft")

                page.set_viewport_size({"width": 390, "height": 844})
                expect(
                    page.get_by_role("heading", name="Today's call queue")
                ).to_be_visible()
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= window.innerWidth + 1"
                ), "Mobile horizontal page overflow"
                screenshot("mobile.png")
                page.get_by_role("button", name="Sign out").click()
                expect(page.get_by_label("Access PIN")).to_be_visible()
                assert not errors, errors
                browser.close()
                print("PASS mobile layout, logout, no uncaught browser errors")
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    run()

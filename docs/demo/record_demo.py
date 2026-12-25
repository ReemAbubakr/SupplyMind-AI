"""
Play the walkthrough of docs/demo/README.md in a real browser and record it.

    pip install playwright && playwright install chromium
    python docs/demo/record_demo.py --record-decision

Needs a running dashboard with results. Writes docs/demo/recording/demo.webm (git-ignored).
--record-decision saves one approval as "Demo" and undoes it at the end. Both entries stay in the decision log, so use the
Docker demo database. Without the option the form is filled in but not saved.
"""

import argparse
import shutil
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

FOLDER = Path(__file__).parent / "recording"
SIZE = {"width": 1440, "height": 900}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://localhost:8501")
    parser.add_argument("--record-decision", action="store_true")
    parser.add_argument("--channel", help="use an installed browser, for example chrome or msedge")
    args = parser.parse_args()

    with sync_playwright() as p:
        browser = p.chromium.launch(channel=args.channel)
        context = browser.new_context(viewport=SIZE, record_video_dir=str(FOLDER), record_video_size=SIZE)
        page = context.new_page()
        main_area = page.get_by_test_id("stMain")

        def step(text: str) -> None:
            print(f"- {text}", flush=True)

        def wait(seconds: float = 3) -> None:
            page.wait_for_timeout(seconds * 1000)

        def open_page(path: str) -> None:
            page.goto(args.url + path)
            page.wait_for_selector(".sm-head", timeout=60_000)
            wait(4)

        def scroll(pixels: int) -> None:
            page.mouse.move(900, 500)
            page.mouse.wheel(0, pixels)
            wait(2)

        step("Role switching")
        open_page("/?view=planner")
        page.get_by_test_id("stSidebar").get_by_role("combobox").first.click()
        page.get_by_role("option", name="Procurement & Finance").click()
        page.get_by_role("heading", name="Procurement & finance").wait_for(timeout=20_000)
        wait()

        step("What-if: vendors deliver 30 days late")
        open_page("/what-if?view=planner")
        slider = main_area.get_by_role("slider").nth(1)
        slider.focus()
        for _ in range(6):
            slider.press("ArrowRight")
        wait(5)

        step("A decision and its impact")
        open_page("/decisions?view=planner")
        main_area.get_by_test_id("stMultiSelect").first.locator("input").click()
        first = page.get_by_role("option").nth(1)            # the first entry selects everything
        product = first.inner_text()
        first.click()
        page.keyboard.press("Escape")
        wait(2)
        main_area.get_by_label("Your name").first.fill("Demo")
        wait(1)
        if args.record_decision:
            page.get_by_role("button", name="Save decision").click()
            page.get_by_test_id("stToast").wait_for(timeout=20_000)
            page.evaluate("document.querySelector('[data-testid=stMain]').scrollTo({top: 0, behavior: 'smooth'})")
            wait(4)
            open_page("/?view=planner")
            scroll(350)

        step("Ask the data: a supported and an unsupported question")
        for question in ("which items need restocking?", "what is the stock price of Apple?"):
            open_page("/ask?view=planner")
            main_area.get_by_label("Your question").fill(question)
            page.get_by_role("button", name="Ask", exact=True).click()
            wait(5)

        if args.record_decision:
            step(f"Undo the decision for {product}")
            open_page("/decisions?view=planner")
            page.get_by_text("Undo a decision").click()
            undo = main_area.get_by_test_id("stExpander").first
            undo.get_by_test_id("stMultiSelect").locator("input").click()
            page.get_by_role("option", name="by Demo").first.click()
            page.keyboard.press("Escape")
            wait(1)
            undo.get_by_label("Your name").fill("Demo")
            page.keyboard.press("Tab")
            wait(1)
            page.get_by_role("button", name="Undo selected").click()
            page.get_by_test_id("stToast").wait_for(timeout=20_000)
            wait()

        failed = page.locator("[data-testid=stException], [data-testid=stAlertContentError]").count()
        video = page.video.path()
        context.close()
        browser.close()
    target = FOLDER / "demo.webm"
    shutil.move(video, target)
    print(f"Recorded {target}. Watch it before you publish it.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

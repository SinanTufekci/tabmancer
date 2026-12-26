"""A made-up last hour of made-up teams, in the shape lasthour hands out: for the tests and pictures of Live."""

from __future__ import annotations

from tabmancer.lasthour import (
    ASKS,
    DONE,
    FAILED,
    NEEDS,
    OK,
    WAITING,
    WORKING,
    Act,
    Away,
    Hour,
    Lane,
    Missed,
    Said,
    Stretch,
)

W, N, A, T = WORKING, NEEDS, ASKS, WAITING
# session (its id is this and "-id"): (from, to, state, words) in minutes before now, to 0: it goes on; what is not told rests
STRETCHES = {
    "atlas-lead": ((64, 51, W, "Read plan.md"), (44, 37, W, "Read routing.md"), (30, 24, W, "Review the routing diff"), (13, 0, W, "Msg → routing")),
    "atlas-tiles": ((60, 46, W, "Edit tiles.rs"), (42, 19, W, "Edit store.rs"), (15, 0, W, "Edit store.rs")),
    "atlas-routing": ((58, 40, W, "Edit bike.rs"), (23, 0, W, "Run cargo test routing")),
    "atlas-render": ((60, 55, W, ""), (49, 27, W, "Edit curves.rs"), (21, 0, W, "Edit labels.rs")),
    "atlas-ios": ((54, 33, W, "Edit AppDelegate.swift"), (29, 11, W, "Sign the build"), (11, 0, N, "Run fastlane beta")),
    "atlas-data": ((95, 0, W, "Run python import_osm.py --region eu"),),
    "atlas-perf": ((47, 38, W, "Measure the frames"), (26, 9, W, "Run the bench on a phone"), (6, 0, W, "")),
    "atlas-tests": ((60, 52, W, ""), (41, 31, W, "Run pytest e2e"), (28, 0, W, "Run pytest e2e -k offline")),
    "billing-lead": ((60, 48, W, "Read audit.md"), (39, 28, W, "Read audit.md")),
    "billing-ledger": ((60, 41, W, "Edit 0041_tables.sql"), (35, 0, W, "Edit 0042_ledger.sql")),
    "billing-import": ((60, 32, W, "Import the invoices of 2019 to 2024"), (26, 2, W, "Check 41,200 rows"), (2, 0, A, "Keep the old numbers?")),
    "billing-api": ((52, 34, W, "Edit routes.ts"), (31, 20, W, "Edit fields.ts"), (12, 0, W, "Edit routes.ts")),
    "billing-tests": ((45, 36, W, "Run npm test"), (18, 0, W, "Run npm test -- ledger")),
    "shop-lead": ((60, 54, W, ""), (46, 39, W, "Read plan.md"), (9, 0, W, "")),
    "shop-api": ((60, 43, W, "Edit stripe.ts"), (38, 22, W, "Edit refunds.ts"), (17, 0, W, "Edit webhook.ts")),
    "shop-ui": ((57, 29, W, "Edit Checkout.tsx"),),
    "shop-tests": ((60, 38, W, "Run the end-to-end tests"), (38, 0, N, "Run npx playwright install")),
    "search-lead": ((60, 56, W, ""), (50, 37, W, "Write report.md"), (37, 0, T, "")),
    "launch-copy": ((34, 25, W, "Edit headline.md"), (16, 0, W, "Write hero.md")),
    "launch-lead": ((60, 48, W, "Read brief.md"),),
    "nightly": ((21, 15, W, "Read the logs of yesterday"), (15, 0, N, "Run ssh logs tail -n 2000 app.log")),
    "api-server": ((33, 4, W, "Edit bucket.go"), (4, 0, T, "")),
    "pay-bug": ((60, 57, W, ""), (57, 43, T, ""), (43, 22, W, "Search refund_id"), (22, 0, T, "")),
    "cli-tool": ((19, 0, W, "Edit list.py"),),
    "notes": ((60, 0, W, "Run npm run dev"),),
}
UNSURE = {("atlas-data", 95), ("atlas-ios", 29), ("billing-import", 60)}  # a long call there may have waited for your OK
RESTED = ("search-ui", "search-api", "launch-site", "launch-mail")  # open, nothing all the hour
CLIS = {"atlas-perf": "codex", "billing-tests": "agy", "launch-copy": "agy", "cli-tool": "codex"}
YOU = {"atlas-lead": (59, 13), "billing-lead": (59,), "shop-lead": (46,), "api-server": (33,), "pay-bug": (43,), "cli-tool": (19,),
       "nightly": (21,), "billing-import": (26,), "launch-lead": (59,)}
# (at, end or None, words, the command or file, how it ended)
ACTS = {
    "atlas-tests": ((41, 38, "Run the end-to-end tests", "pytest e2e", FAILED), (28, 21, "Run the offline tests", "pytest e2e -k offline", FAILED),
                    (20, 14, "Run the offline tests", "pytest e2e -k offline", OK), (9, None, "Run the offline tests", "pytest e2e -k offline", "")),
    "atlas-tiles": ((42, 41.9, "Read store.rs", "src/tiles/store.rs", OK), (30, 29.8, "Edit store.rs", "src/tiles/store.rs", OK),
                    (15, 14.9, "Edit store.rs", "src/tiles/store.rs", OK), (3, 2.9, "Edit store.rs", "src/tiles/store.rs", OK)),
    "atlas-data": ((95, None, "Run python import_osm.py --region eu", "python import_osm.py --region eu", ""),),
    "shop-tests": ((55, 44, "Run the end-to-end tests", "npx playwright test", FAILED), (38, None, "Install the browsers", "npx playwright install", "")),
    "nightly": ((20, 19.9, "Read app.log", "logs/app.log", OK), (15, None, "Read the logs on the server", "ssh logs tail -n 2000 app.log", "")),
}
SAID = ((51, "atlas-lead", "atlas-tiles", "Take the tile store first"), (50.4, "atlas-lead", "atlas-routing", "Bike paths are yours"),
        (48, "billing-lead", "billing-ledger", "Start with the tables"), (48, "launch-lead", "launch-copy", "Three headlines, please"),
        (43, "shop-api", "shop-ui", "The endpoint is up"), (41, "billing-ledger", "billing-api", "Field names are settled"),
        (40, "atlas-routing", "atlas-lead", "Bike paths done"), (39, "shop-lead", "shop-api", "Refunds next"),
        (37.6, "search-lead", "search-ui", "All in, thank you"), (34, "billing-api", "billing-tests", "Ready to test"),
        (31, "atlas-tests", "atlas-routing", "3 tests red"), (29, "shop-ui", "shop-lead", "Checkout screens done"),
        (28, "billing-lead", "billing-import", "Your turn: the old invoices"), (24, "atlas-lead", "atlas-perf", "Please measure on a phone"),
        (23.4, "atlas-lead", "atlas-routing", "Have a look at the red ones"), (22, "shop-api", "shop-tests", "Refunds can be tested"),
        (20, "billing-api", "billing-ledger", "One index is missing"), (18, "shop-api", "billing-api", "Which field has the VAT?"),  # team to team
        (9, "atlas-perf", "atlas-lead", "12 ms a frame"))
AWAY = (41, 1.5)
MISSED = (("nightly", 15, NEEDS, "Run ssh logs tail -n 2000 app.log", True), ("shop-tests", 38, NEEDS, "Run npx playwright install", True),
          ("atlas-ios", 11, NEEDS, "Run fastlane beta", True), ("billing-import", 2, ASKS, "Keep the old numbers?", True),
          ("pay-bug", 22, WAITING, "The webhook is sent twice by the queue.", True), ("api-server", 4, WAITING, "Rate limiting is in.", True),
          ("shop-ui", 29, DONE, "The checkout screens are done.", True))


def the_hour(now: float, minutes: float = 60) -> Hour:
    """The world at now (epoch seconds), looked at from so many minutes before."""
    start = now - minutes * 60

    def at(before: float) -> float:
        return now - before * 60

    def after(before: float) -> bool:
        return before <= minutes

    lanes = {}
    for name in (*STRETCHES, *RESTED):
        stretches = tuple(Stretch(at(a), at(b) if b else None, state, words, (name, a) not in UNSURE)
                          for a, b, state, words in STRETCHES.get(name, ()) if b < minutes)
        acts = tuple(Act(at(a), None if b is None else at(b), words, ran, ended) for a, b, words, ran, ended in ACTS.get(name, ())
                     if b is None or b < minutes)
        lanes[f"{name}-id"] = Lane(f"{name}-id", CLIS.get(name, "claude"), stretches, acts, tuple(at(m) for m in YOU.get(name, ()) if after(m)), start)
    said = tuple(Said(at(m), f"{a}-id", f"{b}-id", gist) for m, a, b, gist in SAID if after(m))
    missed = tuple(Missed(f"{name}-id", at(m), what, words, still) for name, m, what, words, still in MISSED)
    return Hour(now, start, lanes, said, Away(at(AWAY[0]), at(AWAY[1]), missed))

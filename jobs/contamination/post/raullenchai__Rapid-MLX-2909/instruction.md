test(mac): ChatAttachmentJourneyTests.testDragPasteAndRemovalPreserveWireIdentity is flaky (drag/paste/remove control render race)

Flaked during the 0.13.1 release on the DOCS-ONLY PR #2393 (rapid-mac CI run 33038932010, chat golden-flows job 98408522733): testDragPasteAndRemovalPreserveWireIdentity failed at ChatAttachmentJourneyTests.swift:92 after 31.9s — the expected remove control ChatView.Attachment.Remove.cheetah-logo-96.png did not appear. The 8 scripted chat golden flows passed.

**Why flaky, not a regression:** #2393 changes only CHANGELOG.md + docs/release-notes/v0.13.1.md (zero code). The IDENTICAL base c730e45f passed this same chat shard minutes earlier in train-6d #2479's gating run (33037437179, chat job 98403633301 = success). Same code, passed at merge, fails on a docs-only PR → timing/render race in the native drag/paste/remove XCUITest.

**Action:** harden the test — after the drag/paste, wait for the attachment card + its remove control to exist (poll/expectation) before asserting, instead of a fixed settle; consider retrying the drag gesture. Owner: Pixel. Priority: flaky-quarantine follow-up (0.13.2). Not a 0.13.1 blocker.
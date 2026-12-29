# Release checklist

- [ ] Run `./scripts/smoke.sh`
- [ ] Run `python3 -m unittest discover -s tests -p 'test_*.py' -v`
- [ ] Run `./java/test.sh`
- [ ] Run `./scripts/reproduce.sh`
- [ ] Verify clean checkout from a fresh copy/clone
- [ ] Audit public package for credentials, private references, local paths and placeholders
- [ ] Confirm author metadata is Rahul Ratra
- [ ] Tag `v1.0.0`
- [ ] Create GitHub release from `RELEASE_NOTES.md`
- [ ] Verify public repository and release links without sign-in
- [ ] Insert verified repository/release link into the article
- [ ] Confirm CI is green on the tagged revision

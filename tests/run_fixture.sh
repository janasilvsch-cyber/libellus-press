#!/usr/bin/env bash
# End-to-end test on the synthetic fixture: scan -> master -> review -> sync -> build.
set -euo pipefail
cd "$(dirname "$0")/.."
T=tests/fixture
rm -rf $T/work $T/review $T/build $T/master.md $T/changes.log $T/disputes.md $T/chapters.toml
python3 tests/make_fixture.py $T/scan.pdf
python3 pipeline/ocr.py $T
python3 pipeline/collate.py $T
python3 pipeline/clean.py $T
python3 pipeline/structure.py $T
python3 pipeline/review.py $T --all
python3 tests/annotate_like_jack.py $T/review/ch01-review.pdf $T/review/ch01-marked.pdf
python3 pipeline/sync.py $T $T/review/ch01-marked.pdf
python3 pipeline/build.py $T
if python3 pipeline/build.py $T --release 2>/dev/null; then echo "FAIL: release build should be refused"; exit 1; fi
grep -q "silently mend" $T/master.md && grep -q "custom" $T/master.md && ! grep -q "\[\[D" $T/master.md
echo "fixture test passed"

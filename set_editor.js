
const text = "name: Daily scan\n\non:\n  schedule:\n    - cron: \"30 2 * * *\"   # 08:00 IST\n  workflow_dispatch:\n\npermissions:\n  contents: write\n  issues: read\n\nconcurrency:\n  group: radar-scan\n  cancel-in-progress: false\n\njobs:\n  scan:\n    runs-on: ubuntu-latest\n    timeout-minutes: 25\n    steps:\n      - uses: actions/checkout@v4\n\n      - uses: actions/setup-python@v5\n        with:\n          python-version: \"3.11\"\n\n      - name: Fold application status from issues\n        env:\n          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}\n        run: python3 scripts/sync_status.py\n\n      - name: Scan public internship sources\n        run: python3 scripts/ingest.py\n\n      - name: Commit the new data\n        run: |\n          git config user.name \"internship-radar\"\n          git config user.email \"internship-radar@users.noreply.github.com\"\n          git add data\n          if git diff --quiet --cached; then\n            echo \"no changes this run\"\n          else\n            git commit -m \"scan: $(date -u +%Y-%m-%dT%H:%MZ)\"\n            git push\n          fi\n";
const el = document.querySelector('.cm-content');
if (!el) return {ok:false, reason:'no .cm-content'};
const view = (el.cmView && el.cmView.view) || (el.pmViewDesc && el.pmViewDesc.view);
if (!view) return {ok:false, reason:'no cm view'};
view.dispatch({changes:{from:0,to:view.state.doc.length,insert:text}});
view.focus();
return {ok:true, len:view.state.doc.length, head:view.state.doc.toString().slice(0,40)};

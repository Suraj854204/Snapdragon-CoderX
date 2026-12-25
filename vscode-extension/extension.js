// Shows .coderx/findings.json in the Problems panel and as squiggles.
const vscode = require("vscode");

function activate(context) {
  const diagnostics = vscode.languages.createDiagnosticCollection("coderx");
  const S = vscode.DiagnosticSeverity;
  const levels = { CRITICAL: S.Error, MAJOR: S.Error, MINOR: S.Warning, SUGGESTION: S.Information };

  async function refresh() {
    diagnostics.clear();
    for (const folder of vscode.workspace.workspaceFolders || []) {
      try {
        const file = vscode.Uri.joinPath(folder.uri, ".coderx", "findings.json");
        const findings = JSON.parse(Buffer.from(await vscode.workspace.fs.readFile(file)).toString("utf8"));
        const byFile = new Map();
        for (const f of findings) {
          const line = Math.max(0, f.line - 1);
          const text = f.fix ? `${f.description} Fix: ${f.fix}` : f.description;
          const item = new vscode.Diagnostic(new vscode.Range(line, 0, line, 1000), text, levels[f.severity]);
          item.source = "CoderX";
          byFile.set(f.file, [...(byFile.get(f.file) || []), item]);
        }
        for (const [name, items] of byFile) diagnostics.set(vscode.Uri.joinPath(folder.uri, name), items);
      } catch {
        // no review yet, or file is mid-write
      }
    }
  }

  const watcher = vscode.workspace.createFileSystemWatcher("**/.coderx/findings.json");
  watcher.onDidChange(refresh);
  watcher.onDidCreate(refresh);
  watcher.onDidDelete(refresh);
  context.subscriptions.push(diagnostics, watcher);
  refresh();
}

module.exports = { activate };

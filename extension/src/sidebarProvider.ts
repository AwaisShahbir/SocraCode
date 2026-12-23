import * as crypto from 'node:crypto';
import * as vscode from 'vscode';
import type {
  RunInput,
  ExtensionToWebviewMessage,
  WebviewState,
  WebviewToExtensionMessage,
} from './types';

export interface SidebarCallbacks {
  onReady: () => Promise<void>;
  onHelpMe: () => Promise<void>;
  onNextHint: () => Promise<void>;
  onConfirmLevel5: () => Promise<void>;
  onCancelLevel5: () => void;
  onOpenResolvePrompt: () => void;
  onSubmitResolve: (reflection?: string) => Promise<void>;
  onCancelResolvePrompt: () => void;
  onSendFeedback: (hintId: string, helpful: boolean) => Promise<void>;
  onSignIn: () => Promise<void>;
  onSignOut: () => Promise<void>;
  onSetRunInput: (fileKey: string, input: RunInput) => void;
  onOpenAssignment: () => Promise<void>;
  onCloseAssignment: () => Promise<void>;
  onApplySolution: (hintId: string, teacher: boolean) => Promise<void>;
  onGoToLine: (lineNumber: number) => Promise<void>;
}

export class SocraCodeSidebarProvider implements vscode.WebviewViewProvider {
  public static readonly viewType = 'socracode.hintView';

  private view?: vscode.WebviewView;
  private latestState: WebviewState;
  private readonly extensionUri: vscode.Uri;
  private readonly callbacks: SidebarCallbacks;

  constructor(
    extensionUri: vscode.Uri,
    initialState: WebviewState,
    callbacks: SidebarCallbacks
  ) {
    this.extensionUri = extensionUri;
    this.latestState = initialState;
    this.callbacks = callbacks;
  }

  public resolveWebviewView(webviewView: vscode.WebviewView): void {
    this.view = webviewView;
    webviewView.webview.options = {
      enableScripts: true,
      localResourceRoots: [vscode.Uri.joinPath(this.extensionUri, 'media')],
    };
    webviewView.webview.html = this.getHtmlForWebview(webviewView.webview);

    webviewView.webview.onDidReceiveMessage((msg: WebviewToExtensionMessage) => {
      void this.handleMessage(msg);
    });

    webviewView.onDidDispose(() => {
      if (this.view === webviewView) {
        this.view = undefined;
      }
    });
  }

  public reveal(): void {
    this.view?.show?.(true);
  }

  public setState(nextState: WebviewState): void {
    this.latestState = nextState;
    const message: ExtensionToWebviewMessage = {
      type: 'stateUpdate',
      state: nextState,
    };
    void this.view?.webview.postMessage(message);
  }

  public getState(): WebviewState {
    return this.latestState;
  }

  private async handleMessage(msg: WebviewToExtensionMessage): Promise<void> {
    switch (msg.type) {
      case 'ready':
        this.setState(this.latestState);
        await this.callbacks.onReady();
        return;
      case 'helpMe':
        await this.callbacks.onHelpMe();
        return;
      case 'nextHint':
        await this.callbacks.onNextHint();
        return;
      case 'confirmLevel5':
        await this.callbacks.onConfirmLevel5();
        return;
      case 'cancelLevel5':
        this.callbacks.onCancelLevel5();
        return;
      case 'openResolvePrompt':
        this.callbacks.onOpenResolvePrompt();
        return;
      case 'submitResolve':
        await this.callbacks.onSubmitResolve(msg.reflection);
        return;
      case 'cancelResolvePrompt':
        this.callbacks.onCancelResolvePrompt();
        return;
      case 'sendFeedback':
        await this.callbacks.onSendFeedback(msg.hintId, msg.helpful);
        return;
      case 'signIn':
        await this.callbacks.onSignIn();
        return;
      case 'signOut':
        await this.callbacks.onSignOut();
        return;
      case 'setRunInput':
        this.callbacks.onSetRunInput(msg.fileKey, { stdin: msg.stdin, expected: msg.expected });
        return;
      case 'openAssignment':
        await this.callbacks.onOpenAssignment();
        return;
      case 'closeAssignment':
        await this.callbacks.onCloseAssignment();
        return;
      case 'applySolution':
        await this.callbacks.onApplySolution(msg.hintId, msg.teacher);
        return;
      case 'openSettings':
        await vscode.commands.executeCommand('workbench.action.openSettings', 'socracode.');
        return;
      case 'goToLine':
        await this.callbacks.onGoToLine(msg.lineNumber);
        return;
    }
  }

  private getHtmlForWebview(webview: vscode.Webview): string {
    const cssUri = webview.asWebviewUri(
      vscode.Uri.joinPath(this.extensionUri, 'media', 'webview.css')
    );
    const scriptUri = webview.asWebviewUri(
      vscode.Uri.joinPath(this.extensionUri, 'media', 'webview.js')
    );
    const nonce = crypto.randomBytes(16).toString('base64');

    return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta
    http-equiv="Content-Security-Policy"
    content="default-src 'none'; style-src ${webview.cspSource} 'unsafe-inline'; script-src 'nonce-${nonce}';"
  />
  <link href="${cssUri.toString()}" rel="stylesheet" />
  <title>SocraCode Hint Ladder</title>
</head>
<body>
  <div id="live-announcer" class="sr-only" aria-live="polite" aria-atomic="true"></div>
  <main id="app-root" aria-label="SocraCode Hint Ladder"></main>
  <script nonce="${nonce}" src="${scriptUri.toString()}"></script>
</body>
</html>`;
  }
}

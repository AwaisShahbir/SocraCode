/** Runs inside VS Code. Uses the extension like a student: real files, commands, programs and server. */
import * as assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import * as fs from 'node:fs';
import * as path from 'node:path';
import * as vscode from 'vscode';
import type { SocraCodeExtensionApi } from '../../src/extension';

const url = process.env.SOCRA_TEST_URL ?? '';
const dir = process.env.SOCRA_TEST_DIR ?? '';

async function post(route: string, body: object, token?: string): Promise<any> {
  const response = await fetch(url + route, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-SocraCode-Client': 'extension', ...(token && { Authorization: `Bearer ${token}` }) },
    body: JSON.stringify(body),
  });
  assert.ok(response.ok, `${route}: ${response.status}`);
  return response.json();
}

const newPerson = (extra: object) => {
  const login = { email: `${randomUUID()}@example.com`, password: randomUUID() };
  return post('/auth/register', { name: 'Test person', ...login, ...extra }).then((answer) => ({ ...login, token: answer.access_token as string }));
};

async function openFile(name: string, code: string): Promise<vscode.TextDocument> {
  const file = path.join(dir, name);
  fs.writeFileSync(file, code);
  const document = await vscode.workspace.openTextDocument(file);
  await vscode.window.showTextDocument(document);
  return document;
}

async function replaceText(document: vscode.TextDocument, code: string): Promise<void> {
  const edit = new vscode.WorkspaceEdit();
  edit.replace(document.uri, new vscode.Range(0, 0, document.lineCount, 0), code);
  await vscode.workspace.applyEdit(edit);
}

export async function run(): Promise<void> {
  const report: string[] = [];
  const say = (text: string) => report.push(text);
  try {
    await vscode.workspace.getConfiguration('socracode').update('backendUrl', url, vscode.ConfigurationTarget.Global);
    const teacher = await newPerson({ role: 'instructor' });
    const cls = await post('/classes', { name: 'Course' }, teacher.token);
    await post('/assignments', {
      class_id: cls.id, title: 'Average mark', language: 'python', description: 'Work out the average.',
      starter_code: 'marks = [4, 5]\nprint(sum(marks) / len(mark))\n', reference_solution: 'SECRET = 1\n', constraints: 'Use sum', max_level_allowed: 2,
    }, teacher.token);
    const student = await newPerson({});

    const extension = vscode.extensions.all.find((e) => e.packageJSON.name === 'socracode-vscode') as vscode.Extension<SocraCodeExtensionApi> | undefined;
    assert.ok(extension);
    const { getState, setRunInput } = await extension.activate();
    const command = (name: string) => vscode.commands.executeCommand(`socracode.${name}`);

    // Answers for the questions VS Code would ask the student.
    const answers: string[] = [];
    const window = vscode.window as any;
    window.showInputBox = async () => answers.shift();
    const questions: string[] = [];
    window.showInformationMessage = async (text: string, ...rest: any[]) => {
      questions.push(`${text} ${rest[0]?.detail ?? ''}`);
      return rest.find((item) => typeof item === 'string');
    };
    window.showQuickPick = async (items: any[]) => items[0];

    answers.push(student.email, student.password);
    await command('signIn');
    assert.equal(getState().user?.email, student.email);
    say('ok  sign in');

    const loop = await openFile('scores.py', 'scores = [3, 4]\nfor i in range(3):\n    print(scores[i])\n');
    await command('helpMe');
    assert.equal(getState().status, 'active', getState().errorMessage);
    for (let level = 2; level <= 4; level += 1) {
      await command('nextHint');
      assert.equal(getState().attempt?.current_level, level);
    }
    assert.match(getState().hints[2].text, /line/i);
    await command('nextHint');
    assert.equal(getState().showLevel5Confirm, true, 'level 5 asks first');
    assert.equal(getState().hints.length, 4);
    await command('nextHint');
    const solution = getState().hints[4]?.solution_code;
    assert.ok(solution);
    say('ok  five hint levels, level 5 only after a confirmation');

    await replaceText(loop, solution);
    await command('helpMe');
    assert.equal(getState().status, 'clean_run', getState().errorMessage);
    assert.ok(getState().attempt, 'can be marked as fixed');
    say('ok  the corrected program runs and can be marked as fixed');

    await openFile('age.py', 'age = int(input("Age: "))\nprint("Next year:", age + 1)\n');
    await command('helpMe');
    assert.equal(getState().askForInput, true);
    setRunInput({ stdin: '41', expected: '' });
    await command('helpMe');
    assert.equal(getState().status, 'clean_run', getState().errorMessage);
    assert.match(getState().lastRun?.stdout ?? '', /Next year: 42/);
    say('ok  a program that asks for input');

    await openFile('area.py', 'width = 3\nheight = 4\nprint(width + height)\n');
    setRunInput({ stdin: '', expected: '12' });
    await command('helpMe');
    assert.equal(getState().status, 'active', getState().errorMessage ?? getState().statusMessage);
    assert.match(getState().statusMessage, /not what you expected/);
    say('ok  a wrong result, found with the correct output');

    await openFile('label.py', 'a = 5\nb = 3\nprint("Addition =", a - b)\n');
    await command('helpMe');
    assert.match(getState().statusMessage, /does not match its label/);
    say('ok  a wrong result, found from its label');

    fs.writeFileSync(path.join(dir, 'helper.py'), 'def double(x):\n    return x * 2\n');
    fs.writeFileSync(path.join(dir, 'data.txt'), '21');
    await openFile('uses_files.py', 'from helper import double\nprint(double(int(open("data.txt").read())))\n');
    await command('helpMe');
    assert.match(getState().lastRun?.stdout ?? '', /42/, getState().lastRun?.stderr);
    say('ok  a program that uses the files next to it');

    await openFile('Names.java', 'public class Names {\n  public static void main(String[] args) {\n    String[] names = {"A"};\n    System.out.println(names[1]);\n  }\n}\n');
    await command('helpMe');
    assert.equal(getState().status, 'active', getState().errorMessage);
    say('ok  Java');

    await vscode.commands.executeCommand('workbench.action.closeAllEditors');
    const file = path.join(dir, 'average_mark.py');
    window.showSaveDialog = async () => vscode.Uri.file(file);
    answers.push(cls.join_code);
    await command('openAssignment');
    assert.equal(getState().assignment?.title, 'Average mark', getState().errorMessage);
    assert.ok(questions.some((q) => q.includes(teacher.email)), 'shows whose class it is before joining');
    assert.match(fs.readFileSync(file, 'utf8'), /len\(mark\)/);
    assert.ok(!JSON.stringify(getState()).includes('SECRET'));
    await command('helpMe');
    await command('nextHint');
    await command('nextHint');
    assert.equal(getState().attempt?.max_level_allowed, 2);
    assert.equal(getState().hints.length, 2, 'the limit of the assignment holds');
    say('ok  join a class, open its assignment, hints stop at its limit');

    await command('signOut');
    assert.equal(getState().user, null);
    say('ok  sign out');
    say('All passed.');
  } catch (error) {
    say(`FAILED ${error instanceof Error ? error.stack : String(error)}`);
    throw error;
  } finally {
    fs.writeFileSync(path.join(dir, 'report.txt'), report.join('\n'));
  }
}

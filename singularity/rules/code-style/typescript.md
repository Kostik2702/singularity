---
paths:
  - "**/*.ts"
  - "**/*.tsx"
  - "**/*.mts"
  - "**/*.cts"
  - "**/*.js"
  - "**/*.jsx"
  - "**/*.mjs"
  - "**/*.cjs"
---
# Code style: TypeScript and JavaScript
- Applies to code you add or change.
- A project's written rules (CLAUDE.md, a project document, the linter or formatter config) win, including its own place for types and constants. The habit of neighbouring code does not.
- Old code is rewritten only under a ticket of its own.

Claude Code loads this file by itself only for files inside the session folder; before editing a file outside it, read this file.

## 1. Types live apart from code
Put types in `common/types/<area>/<entity>.ts`, one file per entity, and import from that file. Every variant of a union has its own name and the top type only lists the names; an object is an `interface`, a union or a derived type is a `type`; a code file declares no types and no anonymous object type. A type name is understood without its file name and occurs once in the common folder: not `Options`, `Entry`, `T`, but `EditorSessionOptions`, `HistoryEntry`, `Translate`.
Why: a reader opens the one type they need, and a named variant can be imported and talked about; next to the code the file told what a name meant, in a common folder nothing does.
```ts
// Bad: store.ts
export type Command =
  | { type: 'addNode'; node: { id: string; title: string } }
  | { type: 'removeNode'; id: string };

// Good: common/types/editor/command.ts
export interface AddNodeCommand { type: typeof COMMAND.addNode; node: NewNode }
export interface RemoveNodeCommand { type: typeof COMMAND.removeNode; id: string }
export type Command = AddNodeCommand | RemoveNodeCommand;
```

## 2. A string with a meaning is written once
Used in several files: a map in `common/constants/<area>/<entity>.ts`; used in one file: a constant at its top. Types take the value from there (`typeof COMMAND.addNode`). A map rather than an enum keeps a plain string compatible. Not meant: interface texts, translation keys, style classes, field names. Tests keep literal strings: they check the value independently.
Why: a repeated literal can be mistyped in one place, and a rename has to hunt for every copy.
```ts
// Bad
if (command.type === 'addNode') { send({ type: 'addNode', node }); }

// Good: common/constants/editor/command.ts, then the code
export const COMMAND = { addNode: 'addNode', removeNode: 'removeNode' } as const;

if (command.type === COMMAND.addNode) { send({ type: COMMAND.addNode, node }); }
```

## 3. Blank lines between logical parts, braces on every `if`
Leave a blank line after a block of declarations, before and after an `if` with its `else`, a loop, a `switch` and a `try`, and before `return`; keep consecutive declarations together; do the same inside nested blocks.
Why: the steps of the logic are seen at a glance, and a statement added to an `if` cannot fall outside it.
```ts
// Bad
const edges = target.edges.filter(isOwn);
if (edges.length > 0) send(removeEdges(edges));
return edges.length;

// Good
const edges = target.edges.filter(isOwn);

if (edges.length > 0) {
  send(removeEdges(edges));
}

return edges.length;
```

## 4. Conditions are simple
At most three parts joined by `&&` and `||`; beyond that, name the check as a function or a variable. Prefer an early `return` to nesting. Function complexity up to 10, nesting depth up to 3.
Why: the reader has to evaluate a long condition in their head; a name states it.
```ts
// Bad
if (step !== null && merge !== null && step.key === merge.key &&
    (merge.gesture || now - step.time <= MERGE_WINDOW)) { join(step, change); }

// Good
function continuesStep(step: Step | null, merge: Merge | null, now: number): boolean {
  if (step === null || merge === null || step.key !== merge.key) {
    return false;
  }

  return merge.gesture || now - step.time <= MERGE_WINDOW;
}
```

## 5. No ternary inside a ternary
Use `if` with an early `return`, a map of values or a named function.
Why: the reader cannot tell which `:` answers which `?`.
```ts
// Bad
return isContract(cmd) ? runContract(cmd) : isLinked(cmd) ? runLinked(cmd) : runSchema(cmd);

// Good
if (isContract(cmd)) {
  return runContract(cmd);
}

if (isLinked(cmd)) {
  return runLinked(cmd);
}

return runSchema(cmd);
```

## 6. Functions are short and named
A function has up to 60 lines of code, a React component up to 100. Do not describe handlers inside a big function: move them out and leave calls with telling names in its body. State the closure shared becomes an explicit object passed first. Do not split just to fit a number.
Why: the body shows what happens, and each handler can be read and tested alone.
```ts
// Bad
export function createSync(store: Store) {
  let timer = 0;
  return { save: () => { /* forty lines using timer */ }, load: () => { /* forty more */ } };
}

// Good
export function createSync(store: Store) {
  const context: SyncContext = { store, timer: 0 };

  return { save: () => handleSave(context), load: () => handleLoad(context) };
}
```

## What ESLint checks
The numbers above are defaults: a project may set its own in its linter. The length limit does not apply to `describe` and `it`; ESLint cannot exempt them by name, so it is off for test files. Record what old code already breaks with `eslint --suppress-rule <rule>`; that list only shrinks. ESLint has no built-in rule for rules 1 and 2 and for the three-part limit: check those by reading.
```js
// `stylistic` is imported from @stylistic/eslint-plugin
const size = (max) => ['error', { max, skipBlankLines: true, skipComments: true }];
const declarations = ['const', 'let', 'var'];
const blocks = ['if', 'for', 'while', 'do', 'switch', 'try'];

export default [
  {
    plugins: { '@stylistic': stylistic },
    rules: {
      curly: ['error', 'all'],
      'no-nested-ternary': 'error',
      complexity: ['error', 10],
      'max-depth': ['error', 3],
      'max-lines-per-function': size(60),
      '@stylistic/padding-line-between-statements': ['error',
        { blankLine: 'always', prev: declarations, next: '*' },
        { blankLine: 'any', prev: declarations, next: declarations },
        { blankLine: 'always', prev: '*', next: [...blocks, 'return'] },
        { blankLine: 'always', prev: blocks, next: '*' },
      ],
    },
  },
  // components
  { files: ['**/*.{tsx,jsx}'], rules: { 'max-lines-per-function': size(100) } },
  { files: ['**/*.{test,spec}.*'], rules: { 'max-lines-per-function': 'off' } },
];
```

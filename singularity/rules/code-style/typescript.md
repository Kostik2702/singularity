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

if (command.type === COMMAND.addNode) {
  send({ type: COMMAND.addNode, node });
}
```

## 3. Blank lines between logical parts, braces on every `if`
Leave a blank line after a block of declarations, before and after an `if` with its `else`, a loop, a `switch` and a `try`, and before `return`; keep consecutive declarations together; do the same inside nested blocks. A call of several lines that carries a function body (`it`, an effect, `await act(...)`) is a block too: a blank line on both sides, and the comment above it stays with it. At the top level of a module a function, class, interface, enum or type of several lines has a blank line on both sides, with `export` or without; the overload signatures of one function stay together.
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
    (merge.isGesture || now - step.time <= MERGE_WINDOW_MS)) { join(step, change); }

// Good
function canJoinStep(step: Step | null, merge: Merge | null, now: number): boolean {
  if (step === null || merge === null || step.key !== merge.key) {
    return false;
  }

  return merge.isGesture || now - step.time <= MERGE_WINDOW_MS;
}
```

## 5. No ternary inside a ternary
Use `if` with an early `return`, a map of values or a named function.
Why: the reader cannot tell which `:` answers which `?`.
```ts
// Bad
return isContract(command) ? runContract(command) : isLinked(command) ? runLinked(command) : runSchema(command);

// Good
if (isContract(command)) {
  return runContract(command);
}

if (isLinked(command)) {
  return runLinked(command);
}

return runSchema(command);
```

## 6. Functions are short and named
A function has up to 60 lines of code, a React component up to 100. Do not describe handlers inside a big function: move them out and leave calls with telling names in its body. State the closure shared becomes an explicit object passed first. Do not split just to fit a number.
Why: the body shows what happens, and each handler can be read and tested alone.
```ts
// Bad
export function createSync(store: Store) {
  let timer = 0;
  return { save: () => { /* Forty lines using timer */ }, load: () => { /* Forty more */ } };
}

// Good
export function createSync(store: Store) {
  const context: SyncContext = { store, timer: 0 };

  return { save: () => handleSave(context), load: () => handleLoad(context) };
}
```

## 7. Arguments are named
No bare `true`, `false` or `undefined` among several arguments. At most three parameters, the context of rule 6 included; beyond that, one object with a named type. A single flag argument is fine: `setOpen(true)`. A function of a library or of the browser is called the way it was written: `classList.toggle('a', true)`.
Why: in `open(next, false, true)` nobody can tell what `true` means.
Bad: `open(next, false, true);`. Good: `open(next, { isQuiet: true });`.
`...rest` does not get round the limit of three. A bare value put into a variable just for the call is still bare: make it a field.
Bad: `const SMALL_STEP = false; move(point, key, SMALL_STEP);`. Good: `move(point, key, { isLarge: false });`.

## 8. A yes/no name asks a question
A boolean variable, parameter or field, and a function that answers yes or no, starts with `is`, `has`, `can` or `should`. A name somebody else chose stays: an HTML attribute (`disabled`, `checked`), a library property, `ok` of a result as in `Response.ok`, a field of a saved file or of a foreign API. An action that also reports whether it worked keeps its verb. A hook asks after `use`: `useIsOpen`. Nothing else takes these words: a list, a string, an element or a function that checks and returns nothing is named otherwise. A test helper that only checks starts with `expect`.
Why: `owed` or `kept` reads as a verb in the past tense.
Bad: `let owed = false;`. Good: `let isSchemaOwed = false;`.
Bad: `if (hasRemovedContract(id))` for a call that deletes. Good: `if (removeContract(id))`.
Bad: `const isVisible = ['Logout'];`. Good: `const visible = ['Logout'];`.

## 9. Names are whole words
The only one-letter names are `i`, `x`, `y`, `t` (translate) and `_` for a value nobody needs. A type parameter is a word too: `Value`, not `T`. So is a parameter of a function type. A one-letter name of a library is imported under a word: `import * as zod`. A name does not end in `_` or `$` to differ from a neighbour: give it a word of its own. A letter with a number says nothing (`s1` → `afterEdit`); it stays only where it repeats an identifier of the data in the same file: `const e1 = find('e1')`.
Why: in a chain of `(r) => …` and `(c) => …` the reader has to remember what each letter stands for.
Bad: `responses.filter((r) => isFailure(r));`. Good: `responses.filter((response) => isFailure(response));`.
Bad: `type Run = (c: Contract) => void;`. Good: `type Run = (contract: Contract) => void;`.
Bad: `const world_ = open();`. Good: `const reopenedWorld = open();`.
Bad: `const t0 = performance.now();`. Good: `const startedAt = performance.now();`.

## 10. A number has a name
Every number except -1, 0, 1 and 2 is a constant, and a quantity carries its unit: `delayMs`, `WIDTH_PX`, `LIMIT_BYTES`. Tests keep literal numbers, like the strings of rule 2.
Why: `code === 34` makes sense only with a comment.
Bad: `setTimeout(save, 5000);`. Good: `const SAVE_DELAY_MS = 5000;` at the top of the file, then `setTimeout(save, SAVE_DELAY_MS);`.

## 11. One line, one action
An assignment, an `await` and a check stand on lines of their own: no `a = b = value`, no assignment inside an expression or a `return`, no `await` inside a condition, no `() => void act()` (use an arrow with braces or a named function), no `return void act()`, no comma operator (`() => (stop(), save())`), one declaration per statement (not `const x = 1, y = 2;`), no bare `return;` at the end of a function.
Why: in `if (isHeld && !(await isSettled(current)))` a wait is hidden.
Bad: `if (!(await saveDraft(draft))) { return; }`. Good: `const isDraftSaved = await saveDraft(draft);` before the `if`.

## 12. No condition inside a spread
A plain `if` adds an optional field: no `...(condition && { field })`, no ternary inside `...`.
Why: one has to evaluate the expression to learn whether the field is there.
```ts
// Bad
const options = { url, ...(token && { token }) };

// Good
const options: SendOptions = { url };

if (token) {
  options.token = token;
}
```

## 13. Markup only names a handler
In JSX a handler is the name of a function whose body lives above `return`; an arrow that only passes an argument is fine: `onClick={() => remove(id)}`. In markup the named function is also the answer to `() => void act()` of rule 11.
Why: the markup shows what happens, not how.
Bad: `<Dialog onClose={() => { setDraft(null); setError(null); }} />`. Good: `<Dialog onClose={handleClose} />`.

## 14. A long choice is a component or a function
A ternary takes at most five lines. A longer one becomes a component with an early `return null` in markup, a function in code.
Why: the second branch is out of sight.
```tsx
// Bad
{actions === undefined ? null : (
  <div className="actions">
    <IconButton onClick={actions.onEdit} />
    <IconButton onClick={actions.onDelete} />
  </div>
)}

// Good: <RowActions actions={actions} /> in the markup
export function RowActions({ actions }: RowActionsProps) {
  if (actions === undefined) {
    return null;
  }

  return <ActionBar onEdit={actions.onEdit} onDelete={actions.onDelete} />;
}
```

## 15. A file has one job
A file has up to 300 lines, blank lines and comments included, and one component; a longer one becomes a folder of files by meaning with an `index.ts` that exports what the file did. A test file has up to 1000 lines, a longer one is split by theme; type files have no line limit. Do not split just to fit a number. A folder holds one theme too: up to 20 code files directly in it, tests aside; more are sorted into folders by theme, of three code files or more, not by kind (`utils`, `helpers`, `hooks`). A file name does not repeat its folder, unless it says nothing without it: `edge-path/grid.ts`, not `edge-path/edge-path-grid.ts`.
Why: in a long file the reader searches for the part they came for.
Bad: one `edit-fields.tsx` with sixteen components. Good: `edit-fields/index.ts`, `edit-fields/text-field.tsx`, `edit-fields/type-cell.tsx`.

## 16. A function of a file is declared with `function`
Not `const name = () => …`. Arrows stay inside calls and expressions.
Why: the functions of a file look alike and differ from its values.
Bad: `const toLabel = (node: SchemaNode) => node.title.trim();`. Good: `function toLabel(node: SchemaNode) { return node.title.trim(); }`.

## 17. Imports start at the root
`./` is for the own folder and the folders inside it; everything else takes the short path from the root (`@/common/…`), never `../`. A project without such a path gets one under a task of its own; until then its habit stays.
Why: `'../../../common/x'` does not say where it leads, and moving the file breaks it.
Bad: `import { formatDate } from '../../common/format';`. Good: `import { formatDate } from '@/common/format';`.

## 18. A comment says why
A comment gives the reason the code cannot state: up to three lines of 120 characters, in English unless a written project rule says otherwise, without task or requirement numbers. It starts with a capital letter; a name from the code stands in backquotes and keeps its case: ``// `save()` waits for the queue``. A comment about a function stands above that function, not above a type next to it. A comment of several lines opens and closes on lines of its own. A link that fits no line may be wider. Names say what the code does: a comment that repeats it is deleted, not translated.
Why: a task number tells the reader nothing, and a retelling drifts away from the code.
Bad: `attempt += 1; // adds one to attempt (TASK-42)`. Good: `attempt += 1; // The server counts attempts from one`.

## 19. No `!` on a value that may be missing
Check the value, or have it arrive ready: a function returns the record it found, not its index. The exception is a hot loop over indexes computed on the line above; the project lists such files in its linter config.
Why: `!` promises what nobody checked, and the program fails in the user's hands.
```ts
// Bad
const entry = schemas[locateSchema(id)]!;

// Good
const entry = findSchema(id);

if (entry === undefined) {
  return missingSchema(id);
}
```

## 20. A test checks one behaviour
A test body has up to 40 lines and up to ten checks, with a blank line between arrange, act and assert; a shared setup is a named function, and a helper that several test files need lives in one shared module. In a table of cases `it.each` with one `%s` in the title takes rows `[name, { … }]`; when the title shows several fields, use a list of objects and a loop with a template title. Compare the values as one object whose fields say what they are. A test title, a row label of a table and an `expect` message say what the program does, in English unless a written project rule says otherwise, start with a small letter and carry no task or requirement number.
Why: when a test with twenty checks fails, nobody can tell what broke.
Bad: `expect([count, isShown]).toEqual([2, false]);`. Good: `expect({ nodeCount, isDialogShown }).toEqual({ nodeCount: 2, isDialogShown: false });`. Bad: `it('TASK-42: check save')`. Good: `it('keeps the draft after a refused save')`.
```ts
// Bad: two behaviours in one test
it('creates a schema', async () => {
  const created = await createOverview();
  expect(created.id).toMatch(/^sch_/);
  expect(await readSchema(created.id)).toEqual(created);
});

// Good
async function createOverview() {
  const project = await openProject();

  return createSchema(project, 'Overview');
}

it('gives a new schema an id', async () => {
  const created = await createOverview();

  expect(created.id).toMatch(/^sch_/);
});

it('reads a new schema back', async () => {
  const created = await createOverview();

  const saved = await readSchema(created.id);

  expect(saved).toEqual(created);
});
```

## 21. Small things, one hand
Why: each is a habit with two spellings, and one of them is enough.
- `===`, never `==`. Bad: `count == 0;`. Good: `count === 0;`. A text is put together with a template, not with `+`: Bad: `dir + '/a';`. Good: `` `${dir}/a`; ``. A value is converted by name: `Boolean(value)`, `Number(text)`, not `!!value`, `+text`.
- In `if … else` and a ternary the direct condition comes first, not its negation. Bad: `!isReady ? wait() : start();`. Good: `isReady ? start() : wait();`.
- Imports go in groups: libraries, then `@/`, then `./`.
- A field named like its value is written short. Bad: `{ id: id }`. Good: `{ id }`.
- A `switch` handles every variant of its value.
- A loop or a named function instead of `reduce`. Bad: `rows.reduce(addRow, table);`. Good: `withRows(table, rows);`.
- An error class declares its fields. Bad: `Object.assign(new Error(message), { code });`. Good: `new SaveError(message, code);`.
- A promise is awaited or let go in so many words. Bad: `save();`. Good: `await save();` or `void save();`.

## What ESLint checks
The numbers above are defaults: a project may set its own in its linter; the length limit of rule 6 does not apply to `describe` and `it`, a test has its own (rule 20).
No ready rule of ESLint or typescript-eslint checks the following, so check it by reading or by a rule of your own: rules 1 (beyond `interface` for an object) and 2, an overload signature followed by another function (3), the three-part limit of rule 4, a bare value held in a variable or hidden in `...rest` (7), a yes/no name on a value that is not yes/no (8: needs types and a rule of your own), the name of a yes/no method or arrow, or of a function with no written `boolean` result (8), whole words beyond one letter and a letter with a number (9), units, and a number inside an object or a JSX prop (10), the length of a ternary (14), one component in a file, the size and theme of a folder and a file name that repeats it (15), what a comment says, backquotes around a name in it, its place and the shape of one of several lines (18), the length and checks of a test, the language, first letter and numbers of its title, its table of cases and helpers repeated across files (20), import groups, and error fields added other than by `Object.assign` (21).
The ready setup is `typescript.eslint.js` next to this file in the engine.

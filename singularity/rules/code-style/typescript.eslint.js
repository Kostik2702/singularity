// ESLint setup for the code style rules in typescript.md, to copy into a project's flat config.
// Needs eslint, typescript-eslint and @stylistic/eslint-plugin; the type-aware rules need a tsconfig.
import stylistic from '@stylistic/eslint-plugin';
import tseslint from 'typescript-eslint';

// Record what old code already breaks with `eslint --suppress-rule <rule>`; that list only shrinks.

const LIMIT = {
  complexity: 10,
  depth: 3,
  parameters: 3,
  functionLines: 60,
  componentLines: 100,
  fileLines: 300,
  testFileLines: 1000,
};

const HOT_LOOP_FILES = ['src/geometry/route.ts']; // A placeholder: each project lists its own

// A project adds the names and calls that its files, APIs and libraries force on it
const FOREIGN_NAMES = '^(checked|disabled|ok|open|readOnly|required|selected)$';
const FOREIGN_CALLS = '/^(addEventListener|removeEventListener|toggle)$/';

const YES_NO_NAME = {
  types: ['boolean'],
  format: ['PascalCase', 'UPPER_CASE'],
  prefix: ['is', 'has', 'can', 'should', 'IS_', 'HAS_', 'CAN_', 'SHOULD_'],
};

// A name padded to differ from its neighbour; a lone `_` and `_unused` stay
const PADDED = '[name=/.[_$]$/]';
const DECLARED_NAMES = [
  'Identifier.id',
  'Identifier.params',
  'TSParameterProperty > Identifier.parameter',
  'AssignmentPattern > Identifier.left',
  'RestElement > Identifier.argument',
  'ObjectPattern > Property > Identifier.value',
  'ArrayPattern > Identifier.elements',
  'CatchClause > Identifier.param',
  ':matches(ImportSpecifier, ImportDefaultSpecifier, ImportNamespaceSpecifier) > Identifier.local',
  ':matches(PropertyDefinition, MethodDefinition)[computed=false] > .key',
];

const DECLARATIONS = ['const', 'let', 'var'];
const BLOCKS = ['if', 'for', 'while', 'do', 'switch', 'try'];
// A call statement that carries a function body: with several lines it is a block too (rule 3)
const CALL_WITH_BODY =
  'CallExpression:has(> :matches(ArrowFunctionExpression, FunctionExpression)[body.type="BlockStatement"])';
const BODY_CALL =
  `ExpressionStatement:has(> ${CALL_WITH_BODY}), ExpressionStatement:has(> AwaitExpression:has(> ${CALL_WITH_BODY}))`;
const BODY_CALL_BLOCK = { selector: BODY_CALL, lineMode: 'multiline' };

// A declaration at the top level of a module, with `export` or without (rule 3)
function atTopLevel(kinds) {
  return `Program > ${kinds}, Program > :matches(ExportNamedDeclaration, ExportDefaultDeclaration):has(> ${kinds})`;
}

const DECLARATION_BLOCK = {
  selector: atTopLevel(
    ':matches(FunctionDeclaration, TSDeclareFunction, ClassDeclaration, TSInterfaceDeclaration, TSEnumDeclaration)',
  ),
};
const TYPE_BLOCK = { selector: atTopLevel('TSTypeAliasDeclaration'), lineMode: 'multiline' };
const OVERLOAD = { selector: atTopLevel('TSDeclareFunction') };
const FUNCTION = { selector: atTopLevel(':matches(FunctionDeclaration, TSDeclareFunction)') };
const CONDITIONAL = ':matches(IfStatement, WhileStatement, DoWhileStatement, ForStatement, ConditionalExpression)';

// Each message starts with the number of its rule: one ESLint rule carries several of them
const RESTRICTED_SYNTAX = [
  {
    message: '7: name the argument',
    selector:
      `:matches(CallExpression, NewExpression)[arguments.length>1]:not([callee.property.name=${FOREIGN_CALLS}])` +
      ' > :matches(Literal[raw=/^(true|false)$/], Identifier[name="undefined"]).arguments',
  },
  {
    message: '8: the name of a yes/no function asks a question',
    selector:
      'FunctionDeclaration[returnType.typeAnnotation.type="TSBooleanKeyword"]:not([id.name=/^(is|has|can|should)[A-Z]/])',
  },
  {
    message: '9: name the parameter with a whole word',
    selector:
      ':matches(TSFunctionType, TSConstructorType, TSMethodSignature, TSCallSignatureDeclaration, TSConstructSignatureDeclaration, TSEmptyBodyFunctionExpression, TSDeclareFunction)' +
      ' > :matches(Identifier.params[name=/^[^ixyt_]$/], RestElement.params[argument.name=/^[^ixyt_]$/])',
  },
  {
    message: '9: give the name a word of its own, not a trailing _ or $',
    selector: DECLARED_NAMES.map((declared) => `${declared}${PADDED}`).join(', '),
  },
  {
    message: '11: await before the condition',
    selector: `${CONDITIONAL} > .test AwaitExpression, ${CONDITIONAL} > AwaitExpression.test`,
  },
  {
    message: '11: use braces or a named function',
    selector: ':matches(ArrowFunctionExpression, ReturnStatement) > UnaryExpression[operator="void"]',
  },
  {
    message: '12: add the field with an if',
    selector:
      ':matches(SpreadElement, JSXSpreadAttribute) > :matches(ConditionalExpression, LogicalExpression[operator="&&"]).argument',
  },
  {
    message: '13: name the handler',
    selector:
      'JSXAttribute[name.name=/^on[A-Z]/] > JSXExpressionContainer' +
      ' > :matches(FunctionExpression, ArrowFunctionExpression[body.type!=/^(CallExpression|ChainExpression)$/])',
  },
  {
    message: '16: declare the function with `function`',
    selector:
      ':matches(Program, Program > ExportNamedDeclaration) > VariableDeclaration > VariableDeclarator' +
      ' > :matches(ArrowFunctionExpression, FunctionExpression).init,' +
      ' ExportDefaultDeclaration > ArrowFunctionExpression.declaration',
  },
  {
    message: '21: use a loop or a named function',
    selector: 'CallExpression[callee.property.name=/^reduce(Right)?$/]',
  },
  {
    message: '21: declare the field in the error class',
    selector:
      'CallExpression[callee.object.name="Object"][callee.property.name="assign"]' +
      ' > NewExpression.arguments[callee.name=/Error$/]',
  },
];

function linesOfCode(limit) {
  return ['error', { max: limit, skipBlankLines: true, skipComments: true }];
}

export default [
  {
    files: ['**/*.{ts,tsx,mts,cts,js,jsx,mjs,cjs}'],
    languageOptions: { parserOptions: { ecmaFeatures: { jsx: true } } },
    plugins: { '@stylistic': stylistic, '@typescript-eslint': tseslint.plugin },
    rules: {
      // Rules 3 to 6
      curly: ['error', 'all'],
      '@stylistic/padding-line-between-statements': [
        'error',
        { blankLine: 'always', prev: DECLARATIONS, next: '*' },
        { blankLine: 'any', prev: DECLARATIONS, next: DECLARATIONS },
        { blankLine: 'always', prev: '*', next: [...BLOCKS, 'return'] },
        { blankLine: 'always', prev: BLOCKS, next: '*' },
        { blankLine: 'always', prev: '*', next: BODY_CALL_BLOCK },
        { blankLine: 'always', prev: BODY_CALL_BLOCK, next: '*' },
        { blankLine: 'always', prev: '*', next: [DECLARATION_BLOCK, TYPE_BLOCK] },
        { blankLine: 'always', prev: [DECLARATION_BLOCK, TYPE_BLOCK], next: '*' },
        // The last entry that matches wins: the signatures of one function stay together
        { blankLine: 'any', prev: OVERLOAD, next: FUNCTION },
      ],
      complexity: ['error', LIMIT.complexity],
      'max-depth': ['error', LIMIT.depth],
      'no-nested-ternary': 'error',
      'max-lines-per-function': linesOfCode(LIMIT.functionLines),

      // Rules 7, 9 and 10
      'max-params': ['error', LIMIT.parameters],
      'id-length': ['error', { min: 2, exceptions: ['i', 'x', 'y', 't', '_'], properties: 'never' }],
      '@typescript-eslint/no-magic-numbers': [
        'error',
        {
          ignore: [-1, 0, 1, 2],
          enforceConst: true,
          ignoreEnums: true,
          ignoreNumericLiteralTypes: true,
          ignoreReadonlyClassProperties: true,
          ignoreTypeIndexes: true,
        },
      ],

      // Rules 11 and 15
      'no-multi-assign': 'error',
      'no-return-assign': ['error', 'always'],
      'no-cond-assign': ['error', 'always'],
      // A comma operator in parentheses is still two actions on one line
      'no-sequences': ['error', { allowInParentheses: false }],
      'one-var': ['error', 'never'],
      'no-useless-return': 'error',
      // Every line counts, blank ones and comments too: the reader scrolls through all of them
      'max-lines': ['error', { max: LIMIT.fileLines }],

      // Rule 17: leave it off in a project that has no short path to its root
      'no-restricted-imports': [
        'error',
        { patterns: [{ regex: '^\\.\\.(/|$)', message: '17: import from the root' }] },
      ],

      // Rule 18; `prettier-ignore` and `v8 ignore` are orders to a tool, which reads them only as written.
      // The rule skips the other directives itself.
      'capitalized-comments': [
        'error',
        'always',
        { ignoreConsecutiveComments: true, ignorePattern: 'prettier-ignore|v8 ignore' },
      ],

      // Rules 19 and 21
      '@typescript-eslint/no-non-null-assertion': 'error',
      eqeqeq: ['error', 'always'],
      'no-negated-condition': 'error',
      'object-shorthand': ['error', 'properties'],
      'prefer-template': 'error',
      'no-implicit-coercion': ['error', { boolean: true, number: true, string: true }],

      // Rules 7, 8, 9, 11, 12, 13, 16 and 21
      'no-restricted-syntax': ['error', ...RESTRICTED_SYNTAX],
    },
  },
  {
    // These need types
    files: ['**/*.{ts,tsx,mts,cts}'],
    languageOptions: { parser: tseslint.parser, parserOptions: { projectService: true } },
    rules: {
      // Rule 1
      '@typescript-eslint/consistent-type-definitions': ['error', 'interface'],
      '@typescript-eslint/naming-convention': [
        'error',
        { selector: ['variable', 'parameter'], ...YES_NO_NAME },
        { selector: ['variable', 'parameter'], modifiers: ['destructured'], types: ['boolean'], format: null },
        {
          selector: ['classProperty', 'parameterProperty', 'typeProperty', 'accessor'],
          filter: { regex: FOREIGN_NAMES, match: false },
          ...YES_NO_NAME,
        },
        { selector: 'typeParameter', format: ['PascalCase'], custom: { regex: '^..', match: true } },
      ],
      '@typescript-eslint/switch-exhaustiveness-check': 'error',
      '@typescript-eslint/no-floating-promises': 'error',
    },
  },
  {
    files: ['**/*.{tsx,jsx}'],
    rules: { 'max-lines-per-function': linesOfCode(LIMIT.componentLines) },
  },
  {
    // ESLint cannot exempt `describe` and `it` by name, so the length of a test is left to reading
    files: ['**/*.{test,spec}.*'],
    rules: {
      'max-lines-per-function': 'off',
      'max-lines': ['error', { max: LIMIT.testFileLines }],
      '@typescript-eslint/no-magic-numbers': 'off',
    },
  },
  { files: ['**/common/types/**', '**/*.d.ts'], rules: { 'max-lines': 'off' } },
  { files: HOT_LOOP_FILES, rules: { '@typescript-eslint/no-non-null-assertion': 'off' } },
];

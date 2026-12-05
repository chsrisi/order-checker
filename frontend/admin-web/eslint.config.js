// ESLint flat config for the console (IMPLEMENTATION_PLAN T14.4, spec WS4): the recommended
// rules of @eslint/js, typescript-eslint and eslint-plugin-vue, without formatting rules (no
// Prettier in this project). vue-tsc does the type checking.
import js from '@eslint/js'
import pluginVue from 'eslint-plugin-vue'
import globals from 'globals'
import tseslint from 'typescript-eslint'

// eslint-plugin-vue's "recommended" set includes template layout rules (attributes per line,
// line breaks). Formatting is not linted in this project, so exactly the rules the plugin
// marks as `layout` are off; every correctness and best-practice rule stays.
const vueLayoutOff = Object.fromEntries(
  Object.entries(pluginVue.rules)
    .filter(([, rule]) => rule.meta?.type === 'layout')
    .map(([name]) => [`vue/${name}`, 'off']),
)

export default tseslint.config(
  {
    // Generated API types (npm run gen:api) and build output.
    ignores: ['dist/', 'src/api/schema.d.ts'],
  },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  ...pluginVue.configs['flat/recommended'],
  {
    files: ['**/*.vue'],
    languageOptions: { parserOptions: { parser: tseslint.parser } },
    rules: vueLayoutOff,
  },
  {
    languageOptions: { globals: { ...globals.browser } },
  },
  {
    files: ['vite.config.ts', 'eslint.config.js'],
    languageOptions: { globals: { ...globals.node } },
  },
)

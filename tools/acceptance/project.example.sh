#!/bin/bash
# Sample project acceptance config (sys-design-app values as the example).
# Copy it next to the project, edit it and point to it: export ACC_PROJECT_CONF=/path/to/config.sh
# shellcheck disable=SC2034  # the variables are read by acc-lib.sh
# acc-lib.sh sources this file with `.`, so it must be valid bash.

# Required. The working folder of the lead/tester (copies and logs/ go here). The brief issues it; it is not hard-wired here.
: "${ACC_S:?set ACC_S - the acceptance working folder from the Environment section of the brief}"

# Required. The root of the project repository (the REPO of the brief).
: "${ACC_REPO:?set ACC_REPO - the project repository root from the Environment section of the brief}"

# NOT set here: ACC_PORT. The port of the acceptance dev server is issued by the brief (an environment variable with no
# default; the port of the lead application is never taken). acc-lib.sh refuses in port_free/pw/pwsetup when it is unset.

# Paths from the repository that are put into a copy as a symbolic link (heavy dependencies).
ACC_LINK_DEPS="node_modules"

# What rsync does not copy in copy_tree (names/patterns separated by spaces). .git is always excluded.
ACC_COPY_EXCLUDES="node_modules target dist .vite-cache"

# The end-to-end stand of the project: called by pwsetup INSIDE the copy, writes the configs for the port of the brief.
acc_pwsetup() {
  : "${ACC_PORT:?set ACC_PORT - the port from the brief}"
  cat > vite.acc.config.mjs <<EOV
import { mergeConfig } from 'vite';
import base from './vite.config.ts';
export default mergeConfig(base, { cacheDir: import.meta.dirname + '/.vite-cache', server: { port: $ACC_PORT, strictPort: true } });
EOV
  cat > playwright.acc.config.ts <<EOP
import { defineConfig } from '@playwright/test';
export default defineConfig({
  testDir: 'tests/e2e',
  use: { baseURL: 'http://localhost:$ACC_PORT' },
  webServer: { command: 'npx vite --config vite.acc.config.mjs', url: 'http://localhost:$ACC_PORT', reuseExistingServer: false },
  projects: [{ name: 'chromium', use: { browserName: 'chromium' } }],
});
EOP
}

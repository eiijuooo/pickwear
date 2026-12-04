import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
import {fileURLToPath} from 'node:url';
const root=fileURLToPath(new URL('.',import.meta.url));
export default defineConfig({root,plugins:[react()],publicDir:false,build:{outDir:fileURLToPath(new URL('../../output/v1-design-preview-20261124',import.meta.url)),emptyOutDir:false,
  rollupOptions:{input:{index:root+'index.html',mobile:root+'mobile.html'}}}});

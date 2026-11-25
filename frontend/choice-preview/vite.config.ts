import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
import {fileURLToPath} from 'node:url';
const root=fileURLToPath(new URL('.',import.meta.url));
export default defineConfig({root,plugins:[react()],publicDir:false,build:{outDir:fileURLToPath(new URL('../../output/v1-choice-preview-20261125',import.meta.url)),emptyOutDir:false,
  rollupOptions:{input:{index:root+'index.html',current:root+'current.html',review:root+'review.html',mobile:root+'mobile.html'}}}});

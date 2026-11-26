import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
import {fileURLToPath} from 'node:url';
const root=fileURLToPath(new URL('.',import.meta.url));
const proxy={'/api/images/':{target:'http://127.0.0.1:20081'},'/api':{target:'http://127.0.0.1:20000',changeOrigin:true},'/health':{target:'http://127.0.0.1:20000'}};
export default defineConfig({root,plugins:[react()],build:{outDir:'../../output/v1-demo-candidate-20261126',emptyOutDir:false,rollupOptions:{input:{index:root+'index.html',board:root+'current-board.html'}}},
  server:{host:'127.0.0.1',port:19682,strictPort:true,proxy},preview:{host:'127.0.0.1',port:19682,strictPort:true,proxy}});

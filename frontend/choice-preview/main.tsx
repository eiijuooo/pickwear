import {createRoot} from 'react-dom/client';
import {Preview} from './Preview';
import './choice.css';
const variant=new URLSearchParams(location.search).get('variant')==='b'?'b':'a';
fetch('/data.json').then(r=>r.json()).then(data=>createRoot(document.getElementById('root')!).render(<Preview data={data} variant={variant}/>));

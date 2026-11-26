import {createRoot} from 'react-dom/client';
import {Preview} from './Preview';
import './choice.css';
import './toolbar.css';
import './followup.css';
import {loadFixtures} from './types';
const variant=new URLSearchParams(location.search).get('variant')==='b'?'b':'a';
loadFixtures().then(data=>createRoot(document.getElementById('root')!).render(<Preview data={data} variant={variant}/>));

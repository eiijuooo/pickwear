import {createRoot} from 'react-dom/client';
import {Baseline,installReplay} from './Baseline';
import '../src/styles.css';
import '../src/panels.css';
import '../src/responsive.css';
import '../src/search-context.css';
import './toolbar.css';
fetch('/data.json').then(r=>r.json()).then(data=>{installReplay(data);createRoot(document.getElementById('root')!).render(<Baseline/>);});

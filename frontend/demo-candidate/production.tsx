// Production candidate entry: same-origin API, normal browser identity, no preview adapters.
import {createRoot} from 'react-dom/client';
import Candidate from './Candidate';
import '../src/styles.css';
import '../src/panels.css';
import '../src/responsive.css';
import '../src/search-context.css';
import './candidate.css';
import './polish.css';
document.body.classList.add('demo-candidate');
createRoot(document.getElementById('root')!).render(<Candidate/>);

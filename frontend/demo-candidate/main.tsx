import {createRoot} from 'react-dom/client';
import App from '../src/App';
import Candidate from './Candidate';
import '../src/styles.css';
import '../src/panels.css';
import '../src/responsive.css';
import '../src/search-context.css';
import './candidate.css';
import './polish.css';
const baseline=new URLSearchParams(location.search).get('view')==='current';
document.body.classList.toggle('demo-candidate',!baseline);
createRoot(document.getElementById('root')!).render(<>
  <div className="preview-context">격리 실제 API · 새 시험 사용자/Redis · 기존 성공 벡터 재사용 · 공급자 호출 0회
    <nav><a href="/">데모 후보</a><a href="/?view=current">현재 화면</a><a href="http://127.0.0.1:19681/">기존 응답 재생 A/B</a></nav>
  </div>{baseline?<App/>:<Candidate/>}
</>);

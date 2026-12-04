import { createRoot } from "react-dom/client";
import App from "./customer/Customer";
import "./customer/customer.css";
import "./customer/illustrations.css";
import "./panels.css";
import './search-context.css';
import {MemberGate} from './customer/MemberGate';
import {MEMBER_MODE} from './memberSession';
createRoot(document.getElementById("root")!).render(MEMBER_MODE?<MemberGate><App /></MemberGate>:<App />);

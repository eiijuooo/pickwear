import { useId } from "react";
type Category = "상의" | "하의" | "아우터";
const colorMap: Record<string, {hex: string}> = {gray:{hex:"#92959e"},navy:{hex:"#383b54"},beige:{hex:"#c8bea8"}};

type IconName =
  | "arrow"
  | "back"
  | "check"
  | "search"
  | "image"
  | "spark"
  | "sliders"
  | "link"
  | "pin"
  | "refresh"
  | "close"
  | "chevron"
  | "bag"
  | "info";
const paths: Record<IconName, React.ReactNode> = {
  arrow: (
    <>
      <path d="M4 12h15m-6-6 6 6-6 6" />
    </>
  ),
  back: (
    <>
      <path d="M20 12H5m6-6-6 6 6 6" />
    </>
  ),
  check: <path d="m5 12 4 4L19 6" />,
  search: (
    <>
      <circle cx="10.5" cy="10.5" r="6.5" />
      <path d="m16 16 4 4" />
    </>
  ),
  image: (
    <>
      <rect x="3" y="3" width="18" height="18" rx="4" />
      <circle cx="8" cy="8" r="1.5" />
      <path d="m3 17 5-5 4 4 4-6 5 7" />
    </>
  ),
  spark: (
    <>
      <path d="m12 3 2.4 6.6L21 12l-6.6 2.4L12 21l-2.4-6.6L3 12l6.6-2.4L12 3Z" />
      <path d="m20 2 .5 1.5L22 4l-1.5.5L20 6l-.5-1.5L18 4l1.5-.5L20 2Z" />
    </>
  ),
  sliders: (
    <>
      <path d="M4 7h5m5 0h6M4 17h9m5 0h2" />
      <circle cx="11.5" cy="7" r="2.5" />
      <circle cx="15.5" cy="17" r="2.5" />
    </>
  ),
  link: (
    <>
      <path d="M14 3h7v7m0-7L10 14" />
      <path d="M10 4H5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h13a2 2 0 0 0 2-2v-5" />
    </>
  ),
  pin: (
    <>
      <path d="m8 3 9 3-3 5 1 5-5-2-5 2 2-6 1-7Zm2 11-5 7" />
    </>
  ),
  refresh: (
    <>
      <path d="M20 8a8 8 0 0 0-14-3L3 8m0-5v5h5m-4 8a8 8 0 0 0 14 3l3-3m0 5v-5h-5" />
    </>
  ),
  close: <path d="m6 6 12 12M6 18 18 6" />,
  chevron: <path d="m9 5 7 7-7 7" />,
  bag: (
    <>
      <path d="M5 7h14l2 14H3L5 7Z" />
      <path d="M8 8V6a4 4 0 0 1 8 0v2" />
    </>
  ),
  info: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 11v6m0-10v.1" />
    </>
  ),
};
export function Icon({
  name,
  size = 18,
  className = "",
}: {
  name: IconName;
  size?: number;
  className?: string;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
    >
      {paths[name]}
    </svg>
  );
}
export function Garment({
  category = "상의",
  color = "gray",
  accent = false,
  className = "",
  outline = false,
}: {
  category?: Category;
  color?: string;
  accent?: boolean;
  className?: string;
  outline?: boolean;
}) {
  const id = useId().replace(/:/g, "");
  const hex = colorMap[color]?.hex || color;
  return (
    <svg viewBox="0 0 200 190" className={`garment ${className}`} fill="none" aria-hidden="true">
      <defs>
        <linearGradient
          id={`fabric${id}`}
          x1="30"
          y1="30"
          x2="170"
          y2="180"
          gradientUnits="userSpaceOnUse"
        >
          <stop stopColor={hex} />
          <stop offset="1" stopColor={hex} stopOpacity=".78" />
        </linearGradient>
        <filter id={`shadow${id}`} x="-30%" y="-20%" width="160%" height="160%">
          <feDropShadow dx="0" dy="7" stdDeviation="5" floodColor="var(--pw-ink)" floodOpacity=".12" />
        </filter>
      </defs>
      <g
        fill={outline ? "none" : `url(#fabric${id})`}
        stroke={outline ? "#cbc7bf" : "#20232a"}
        strokeOpacity={outline ? 1 : 0.18}
        strokeWidth="1.2"
        strokeLinejoin="round"
        filter={outline ? undefined : `url(#shadow${id})`}
      >
        {category === "상의" ? (
          <>
            <path d="M76 33C77 14 87 8 100 8s23 6 24 25l19 9 34 55-20 14-22-31 1 85H64l1-85-22 31-20-14 34-55 19-9Z" />
            <path
              d="M76 33c5 13 16 20 24 20s19-7 24-20c-4-13-13-18-24-18s-20 5-24 18Z"
              fill={outline ? "none" : "#252832"}
              fillOpacity=".19"
            />
            <path
              d="M81 31c4 8 11 16 19 22 8-6 15-14 19-22M100 53v25m-8-28-3 36m19-36 3 36"
              strokeOpacity=".3"
            />
            <path d="m80 116-8 24c16 6 40 6 56 0l-8-24H80Zm-16 40h72m-95-57 8 10m103 0 8-10" />
            <path d="m65 80 4-25m66 25-4-25" strokeOpacity=".11" />
            {accent && (
              <path
                d="m78 86 13 9 9-16 9 16 13-9-7 20H85l-7-20Z"
                fill={outline ? "none" : "#f6f2e9"}
                stroke="none"
              />
            )}
          </>
        ) : category === "하의" ? (
          <>
            <path d="m65 18-8 65-7 89 39 2 12-99 10 99 39-2-8-89-7-65H65Z" />
            <path d="M65 29h70M100 30v45m-32-44c1 16-3 25-10 29m74-29c0 16 3 25 9 29M52 160l38 2m20 0 38-2" />
            <path d="m84 37-9 117m41-117 10 117" strokeOpacity=".09" />
            {accent && <path d="m62 49-9 109m84-109 10 109" stroke="#efede7" strokeWidth="4" />}
          </>
        ) : (
          <>
            <path d="m79 25-22 12-30 63 21 11 18-34-4 91h76l-4-91 18 34 21-11-30-63-22-12-21 15-21-15Z" />
            <path d="m79 25 6-13h30l6 13-21 15-21-15Z" />
            <path d="M100 40v128M64 157h72m-58-39-8 22m52-22 8 22M40 99l10 5m100 0 10-5" />
            <path
              d="m79 25 11 30 10-15 10 15 11-30"
              fill={outline ? "none" : "#24262c"}
              fillOpacity=".12"
            />
            {accent && (
              <path d="m53 52-17 48m111-48 17 48M67 79h66" stroke="#ece8df" strokeWidth="4" />
            )}
          </>
        )}
      </g>
    </svg>
  );
}
export function SearchIllustration() {
  return (
    <div className="story-art search-art">
      <div className="art-orbit" />
      <div className="photo-tile">
        <div className="photo-corners" />
        <Garment />
        <span>내가 찾던 그 옷</span>
      </div>
      <div className="art-search">
        <Icon name="search" size={17} />
        <span>이런 옷, 어디 없을까?</span>
        <span className="search-cursor" />
      </div>
      <span className="floating-spark">
        <Icon name="spark" size={24} />
      </span>
    </div>
  );
}
export function CriteriaIllustration({styleMode=false}:{styleMode?:boolean}={}) {
  if(styleMode)return <div className="story-art criteria-art"><div className="mini-criteria">
    <div className="mini-title"><Icon name="sliders" size={15}/>선택한 스타일<span>지정 안 함도 가능</span></div>
    <div className="mini-pref"><span>직접 고르기</span><strong>최대 2개</strong></div>
    <p className="illustration-guidance">둘 중 하나에 직접 맞는 상품을 먼저 비교해요.</p>
  </div><div className="floating-chip"><Icon name="check" size={14}/>같은 후보에서 비교</div></div>;
  return (
    <div className="story-art criteria-art">
      <div className="mini-criteria">
        <div className="mini-title">
          <Icon name="sliders" size={15} />
          적용한 설정<span>선택한 유형</span>
        </div>
        <div className="mini-pref">
          <span>주로 반영</span>
          <strong>
            70<small>%</small>
          </strong>
        </div>
        <div className="mini-track">
          <i />
          <i />
        </div>
        <div className="mini-pref secondary">
          <span>함께 반영</span>
          <strong>
            30<small>%</small>
          </strong>
        </div>
      </div>
      <div className="floating-chip">
        <Icon name="check" size={14} /> 내 취향에 맞게
      </div>
    </div>
  );
}
export function OutfitIllustration() {
  return (
    <div className="story-art outfit-art">
      <div className="outfit-tile main">
        <span className="tiny-pin">
          <Icon name="pin" size={11} />
          고정
        </span>
        <Garment />
      </div>
      <span className="art-plus">+</span>
      <div className="outfit-tile">
        <Garment category="하의" color="navy" />
      </div>
      <span className="art-plus">+</span>
      <div className="outfit-tile">
        <Garment category="아우터" color="beige" />
      </div>
      <div className="budget-sticker">
        <Icon name="check" size={13} />
        <span>예산 안에서 딱 맞게</span>
      </div>
    </div>
  );
}

import type { Frame } from "../../services/api";
import { clock, pct, ROLE_LABEL } from "../../lib/format";
import type { Marker } from "../../lib/markers";
import { nowFacts } from "../../lib/now";
import { N } from "../ui/N";

/** The clock plus one templated sentence; every number comes from the frame and markers. */
export function NowCard({ frame, markers, children }: { frame: Frame; markers: Marker[]; children?: React.ReactNode }) {
  const f = nowFacts(frame, markers);
  return (
    <div className="now">
      <div className="lbl">Now</div>
      <div className="clock num">{clock(frame.t)}</div>
      <p>
        {f.jungler && <>Their jungler is most often seen in <b>{f.jungler.zone}</b> ({pct(f.jungler.p)}) <N n={f.jungler.n} lowData={f.jungler.lowData} />. </>}
        {f.safest && <>{ROLE_LABEL[f.safest.role]} lane has the lowest gank risk ({pct(f.safest.p)}) <N n={f.safest.n} lowData={f.safest.lowData} />. </>}
        {f.next ? <>Next: {f.next.label.charAt(0).toLowerCase() + f.next.label.slice(1)} at {clock(f.next.t)}.</> : <>No more markers after this minute.</>}
      </p>
      {children}
    </div>
  );
}

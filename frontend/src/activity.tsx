import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, Bell, Check, Clock3 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import type { Activity } from "./api/client";
import { useWorkspace } from "./session";
import { Button, Empty, ErrorState, FormError, Pagination, Skeleton, casePath, formatTime, label } from "./ui";

export function ActivityTimeline({ items, notify = false, compact = false }: {
  items: Activity[]; notify?: boolean; compact?: boolean;
}) {
  const { api } = useWorkspace();
  const cache = useQueryClient();
  const acknowledge = useMutation({
    mutationFn: (item: Activity) => api.acknowledge(item.case_id, item.id),
    onSuccess: () => cache.invalidateQueries({ queryKey: ["activity"] }),
  });
  if (!items.length) return <Empty title={notify ? "No open notifications" : "No recent activity"}
    description={notify ? "New items will appear here as cases need attention." : "Case events will appear here as you work."} />;
  return <>
    <ol className={`timeline ${compact ? "timeline-compact" : ""}`}>
      {items.map((item) => <li key={item.id}>
        <span className="timeline-icon">{notify ? <Bell size={15} /> : <Clock3 size={15} />}</span>
        <div className="timeline-content">
          <Link to={casePath(item.case_id)} className="timeline-title">{label(item.event)} <ArrowUpRight size={13} /></Link>
          <p>{item.client_name} <span aria-hidden="true">·</span> <time dateTime={item.created_at}>{formatTime(item.created_at)}</time></p>
          {notify && !compact && item.message && <p className="activity-message">{item.message}</p>}
          {notify && !compact && (item.acknowledged ? <small className="acknowledged"><Check size={14} /> Acknowledged</small> :
            <Button variant="ghost" onClick={() => acknowledge.mutate(item)} disabled={acknowledge.isPending}>Acknowledge</Button>)}
        </div>
      </li>)}
    </ol>
    <FormError error={acknowledge.error} />
  </>;
}

export function ActivityList({ kind, caseId, clientId, compact = false }: {
  kind: "AUDIT" | "NOTIFICATIONS"; caseId?: string; clientId?: string; compact?: boolean;
}) {
  const { api } = useWorkspace();
  const [offset, setOffset] = useState(0);
  const limit = compact ? 4 : 20;
  const query = useQuery({
    queryKey: ["activity", kind, caseId, clientId, offset, limit],
    queryFn: ({ signal }) => api.activity(kind, offset, { caseId, clientId }, { signal, limit }),
  });
  if (query.isPending) return <Skeleton rows={3} />;
  if (query.isError) return <ErrorState error={query.error} retry={query.refetch} compact={compact} />;
  return <>
    <ActivityTimeline items={query.data.items} notify={kind === "NOTIFICATIONS"} compact={compact} />
    {!compact && <Pagination offset={offset} next={query.data.next_offset} setOffset={setOffset} step={limit} />}
  </>;
}

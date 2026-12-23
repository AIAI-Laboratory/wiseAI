import { Link, useParams } from "react-router-dom";
import { AlertTriangle } from "lucide-react";
import { useRun } from "../lib/events";
import { CreateRunView } from "./CreateRun";
import { Button, Empty, Spinner } from "../components/ui";
import s from "./createRun.module.css";

export function RunView() {
  const { id } = useParams();
  const { run, error } = useRun(id);

  if (error) {
    return (
      <div className={s.page}>
        <Empty
          icon={<AlertTriangle size={24} />}
          title="This run can't be found"
          text={error}
          action={<Link to="/activity"><Button>Go to Activity</Button></Link>}
        />
      </div>
    );
  }

  if (!run) {
    return <div className={s.page}><Spinner size={22} /></div>;
  }

  return <CreateRunView run={run} />;
}

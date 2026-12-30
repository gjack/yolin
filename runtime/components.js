// The building blocks for scenes. Colors, fonts and shapes come from the theme.

import { bars } from "./components/bars.js";
import { checklist } from "./components/checklist.js";
import { closing } from "./components/closing.js";
import { code } from "./components/code.js";
import { compare } from "./components/compare.js";
import { diagram } from "./components/diagram.js";
import { lineChart } from "./components/line-chart.js";
import { media } from "./components/media.js";
import { numberLine } from "./components/number-line.js";
import { progressBars } from "./components/progress.js";
import { stackedBars } from "./components/stacked-bars.js";
import { stat } from "./components/stat.js";
import { stats } from "./components/stats.js";
import { status } from "./components/status.js";
import { summary } from "./components/summary.js";
import { timeline } from "./components/timeline.js";
import { title } from "./components/title.js";

export const components = {
  bars,
  checklist,
  closing,
  code,
  compare,
  diagram,
  "line-chart": lineChart,
  media,
  "number-line": numberLine,
  progress: progressBars,
  "stacked-bars": stackedBars,
  stat,
  stats,
  status,
  summary,
  timeline,
  title,
};

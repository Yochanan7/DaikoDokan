import { AlertCircle, CircleCheck, CircleMinus } from "lucide-react";
import { stockState } from "../services/business";

export default function StockBadge({ product }) {
  const { text, tone } = stockState(product);
  const Icon = tone === "neutral" ? CircleMinus : tone === "success" ? CircleCheck : AlertCircle;
  return <span className={`badge ${tone}`}><Icon size={15} aria-hidden="true" />{text}</span>;
}

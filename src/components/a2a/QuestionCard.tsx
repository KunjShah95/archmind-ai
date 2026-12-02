import { useState } from "react";
import { motion } from "framer-motion";
import { HelpCircle, Loader2, Send } from "lucide-react";
import type { A2AQuestion } from "@/lib/types";
import { actor } from "./meta-data";
import { AgentAvatar } from "./meta";

const QUICK = ["Yes", "No", "Not sure"];

export function QuestionCard({
  question, pending, nodeLabel, onAnswer,
}: {
  question: A2AQuestion;
  pending: boolean;
  nodeLabel: (id: string) => string;
  onAnswer: (answer: string) => void;
}) {
  const [text, setText] = useState("");
  const a = actor(question.agent);
  const submit = (v: string) => {
    const t = v.trim();
    if (t && !pending) { onAnswer(t); setText(""); }
  };
  return (
    <motion.div
      initial={{ opacity: 0, y: 12, scale: 0.98 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      className="moving-border"
      data-testid="question-card"
    >
      <div className="moving-border-inner p-4">
        <div className="mb-2 flex items-center gap-2">
          <AgentAvatar k={question.agent} size={30} />
          <div className="min-w-0">
            <div className="text-xs font-semibold" style={{ color: a.color }}>{a.label} agent needs your input</div>
            <div className="flex items-center gap-1 text-[11px] text-muted-foreground">
              <HelpCircle className="h-3 w-3" /> The debate is paused until you answer
            </div>
          </div>
        </div>
        <p className="text-sm leading-relaxed">{question.question}</p>
        {question.node_ids.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1">
            {question.node_ids.map((id) => (
              <span key={id} className="rounded-md border border-border bg-background/60 px-1.5 py-0.5 text-[11px] text-muted-foreground">{nodeLabel(id)}</span>
            ))}
          </div>
        )}
        <div className="mt-3 flex flex-wrap gap-1.5">
          {QUICK.map((q) => (
            <button
              key={q}
              type="button"
              disabled={pending}
              onClick={() => submit(q)}
              className="rounded-full border border-border bg-background/60 px-3 py-1 text-xs font-medium transition-colors hover:border-primary/60 hover:text-primary disabled:opacity-50"
            >
              {q}
            </button>
          ))}
        </div>
        <form onSubmit={(e) => { e.preventDefault(); submit(text); }} className="mt-2 flex gap-2">
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Type a more detailed answer…"
            aria-label="Your answer"
            disabled={pending}
            className="h-9 min-w-0 flex-1 rounded-md border border-border bg-background px-3 text-sm outline-none focus:border-primary"
          />
          <button
            type="submit"
            disabled={pending || !text.trim()}
            aria-label="Send answer"
            className="btn-glow grid h-9 w-9 shrink-0 place-items-center rounded-md text-white disabled:opacity-50"
          >
            {pending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
          </button>
        </form>
      </div>
    </motion.div>
  );
}

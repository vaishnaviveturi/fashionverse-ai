import React from "react";
import { AlertTriangle, CheckCircle2, ExternalLink, HelpCircle, X } from "lucide-react";
import { SustainabilityReport } from "../types";

interface Props {
  report: SustainabilityReport | null;
  loading: boolean;
  onClose: () => void;
}

export const SustainabilityModal: React.FC<Props> = ({ report, loading, onClose }) => {
  if (!report && !loading) return null;

  return (
    <div className="fixed inset-0 z-50 bg-charcoal/50 backdrop-blur-[1px] flex items-center justify-center p-4">
      <div className="bg-cream border border-stone w-full max-w-3xl max-h-[88vh] overflow-y-auto p-6 md:p-8 relative">
        <button onClick={onClose} aria-label="Close modal" className="absolute top-5 right-5 p-1.5 hover:bg-ivory">
          <X className="w-5 h-5" />
        </button>

        {loading || !report ? (
          <p className="py-12 text-center text-sm text-charcoal/70">Running Corrective RAG sustainability audit…</p>
        ) : (
          <div className="space-y-6">
            <div>
              <span className="text-[10px] uppercase tracking-[0.16em] px-2.5 py-0.5 bg-olive text-cream">
                Confidence: {report.confidence_level.replace("_", " ")}
              </span>
              <h3 className="font-display text-3xl mt-2">{report.product_title}</h3>
              <p className="text-sm text-charcoal/75 mt-2">{report.overview}</p>
            </div>

            <div className="grid md:grid-cols-2 gap-4">
              <div className="bg-white border border-stone p-4">
                <h4 className="text-xs uppercase tracking-[0.14em] flex items-center gap-1.5 text-olive-dark font-medium mb-2">
                  <CheckCircle2 className="w-4 h-4" /> Verified / Referenced Claims
                </h4>
                {report.verified_claims.length === 0 ? (
                  <p className="text-xs text-charcoal/55">None disclosed.</p>
                ) : (
                  <ul className="space-y-2 text-xs">
                    {report.verified_claims.map((c, i) => (
                      <li key={i} className="border-l-2 border-olive pl-2.5">
                        <strong>{c.standard}:</strong> {c.claim}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="bg-white border border-stone p-4">
                <h4 className="text-xs uppercase tracking-[0.14em] flex items-center gap-1.5 text-charcoal font-medium mb-2">
                  <HelpCircle className="w-4 h-4 text-sand" /> Unknown / Undisclosed Data
                </h4>
                <ul className="space-y-1.5 text-xs text-charcoal/75 list-disc list-inside">
                  {report.unknown_fields.map((u, i) => (
                    <li key={i}>{u}</li>
                  ))}
                </ul>
              </div>
            </div>

            <div className="bg-white border border-stone p-4 space-y-2.5">
              <h4 className="text-xs uppercase tracking-[0.14em] flex items-center gap-1.5 font-medium">
                <AlertTriangle className="w-4 h-4 text-olive" /> Material Impact Indicators (Estimated)
              </h4>
              {report.estimated_indicators.length === 0 ? (
                <p className="text-xs text-charcoal/55">Insufficient material data to evaluate indicators.</p>
              ) : (
                report.estimated_indicators.map((ind, i) => (
                  <div key={i} className="text-xs border-b border-stone/60 last:border-0 pb-2 last:pb-0">
                    <span className="font-semibold">{ind.indicator}</span>{" "}
                    <span className="uppercase text-[10px] tracking-[0.1em] px-1.5 py-0.5 bg-ivory border border-stone ml-1">
                      {ind.status}
                    </span>
                    <p className="text-charcoal/70 mt-1">{ind.detail}</p>
                  </div>
                ))
              )}
            </div>

            <div className="bg-white border border-stone p-4 space-y-2.5">
              <h4 className="text-xs uppercase tracking-[0.14em] font-medium">RAG Source Citations</h4>
              {report.citations.map((cit, i) => (
                <div key={i} className="text-xs bg-cream border border-stone p-3">
                  <div className="flex justify-between gap-2">
                    <a
                      href={cit.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="font-medium hover:underline inline-flex items-center gap-1 text-olive-dark"
                    >
                      {cit.title} ({cit.publisher}) <ExternalLink className="w-3 h-3" />
                    </a>
                    <span className="text-[10px] text-charcoal/55">score {cit.relevance_score.toFixed(2)}</span>
                  </div>
                  <p className="text-charcoal/70 mt-1">{cit.excerpt}</p>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

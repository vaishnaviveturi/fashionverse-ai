import React from "react";

interface ErrorBoundaryProps {
  fallbackTitle?: string;
  children: React.ReactNode;
}

interface ErrorBoundaryState {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends React.Component<ErrorBoundaryProps, ErrorBoundaryState> {
  constructor(props: ErrorBoundaryProps) {
    super(props);
    this.state = { hasError: false, message: "" };
  }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { hasError: true, message: error.message };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="editorial-card p-8 text-center space-y-2">
          <p className="text-[10px] uppercase tracking-[0.18em] text-olive-dark">Fallback View</p>
          <h3 className="font-display text-2xl">
            {this.props.fallbackTitle || "Unable to load this interactive module"}
          </h3>
          <p className="text-xs text-charcoal/65">{this.state.message || "WebGL or rendering error occurred."}</p>
          <button
            onClick={() => this.setState({ hasError: false, message: "" })}
            className="btn-secondary mt-2"
          >
            Retry
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}

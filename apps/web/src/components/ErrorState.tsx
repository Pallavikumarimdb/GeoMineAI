import React from "react";

interface ErrorStateProps {
  message: string;
  hint?: string;
  onRetry?: () => void;
}

export const ErrorState: React.FC<ErrorStateProps> = ({ message, hint, onRetry }) => (
  <div className="error-box" role="alert">
    <div>{message}</div>
    {hint && (
      <div style={{ marginTop: "0.25rem", fontWeight: 500 }}>
        Hint: {hint}
      </div>
    )}
    {onRetry && (
      <button type="button" className="btn" style={{ marginTop: "0.4rem" }} onClick={onRetry}>
        Retry
      </button>
    )}
  </div>
);

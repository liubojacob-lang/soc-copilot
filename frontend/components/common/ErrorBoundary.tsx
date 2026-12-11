"use client";

/**
 * Error Boundary Component
 *
 * Catches JavaScript errors anywhere in the child component tree,
 * logs those errors, and displays a fallback UI.
 */

import React, { Component, ErrorInfo, ReactNode } from "react";
import { useTranslations } from "next-intl";

interface DefaultErrorFallbackProps {
  error: Error | null;
  errorInfo: ErrorInfo | null;
  onRetry: () => void;
}

function DefaultErrorFallback({ error, errorInfo, onRetry }: DefaultErrorFallbackProps) {
  const t = useTranslations("errors.boundary");

  return (
    <div className="min-h-[200px] flex items-center justify-center p-8">
      <div className="max-w-md w-full bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg p-6">
        <div className="flex items-start gap-4">
          <div className="flex-shrink-0">
            <svg
              className="w-6 h-6 text-red-600 dark:text-red-400"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"
              />
            </svg>
          </div>
          <div className="flex-1">
            <h3 className="text-lg font-semibold text-red-800 dark:text-red-200">{t("title")}</h3>
            <p className="mt-2 text-sm text-red-700 dark:text-red-300">{t("description")}</p>
            {process.env.NODE_ENV === "development" && error && (
              <details className="mt-4">
                <summary className="cursor-pointer text-sm font-medium text-red-800 dark:text-red-200">
                  {t("details")}
                </summary>
                <pre className="mt-2 text-xs text-red-600 dark:text-red-400 overflow-auto max-h-40 bg-red-100 dark:bg-red-900/40 p-2 rounded">
                  {error.toString()}
                  {errorInfo?.componentStack}
                </pre>
              </details>
            )}
            <div className="mt-4 flex gap-3">
              <button
                onClick={onRetry}
                className="px-4 py-2 text-sm font-medium text-white bg-red-600 hover:bg-red-700 rounded-md transition-colors"
              >
                {t("tryAgain")}
              </button>
              <button
                onClick={() => window.location.reload()}
                className="px-4 py-2 text-sm font-medium text-red-700 dark:text-red-300 bg-red-100 dark:bg-red-900/40 hover:bg-red-200 dark:hover:bg-red-900/60 rounded-md transition-colors"
              >
                {t("reloadPage")}
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

interface Props {
  children: ReactNode;
  fallback?: ReactNode;
  onError?: (error: Error, errorInfo: ErrorInfo) => void;
}

interface State {
  hasError: boolean;
  error: Error | null;
  errorInfo: ErrorInfo | null;
}

export class ErrorBoundary extends Component<Props, State> {
  constructor(props: Props) {
    super(props);
    this.state = {
      hasError: false,
      error: null,
      errorInfo: null,
    };
  }

  static getDerivedStateFromError(error: Error): Partial<State> {
    // Update state so the next render will show the fallback UI
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo): void {
    // Log error to console
    console.error("ErrorBoundary caught an error:", error, errorInfo);

    // Update state with error info
    this.setState({ errorInfo });

    // Call custom error handler if provided
    if (this.props.onError) {
      this.props.onError(error, errorInfo);
    }

    // Report to Sentry if available
    if (
      typeof window !== "undefined" &&
      (
        window as Window & {
          Sentry?: { captureException: (error: Error, options?: Record<string, unknown>) => void };
        }
      ).Sentry
    ) {
      (
        window as Window & {
          Sentry?: { captureException: (error: Error, options?: Record<string, unknown>) => void };
        }
      ).Sentry!.captureException(error, {
        contexts: {
          react: {
            componentStack: errorInfo.componentStack,
          },
        },
      });
    }
  }

  handleRetry = (): void => {
    this.setState({
      hasError: false,
      error: null,
      errorInfo: null,
    });
  };

  render(): ReactNode {
    if (this.state.hasError) {
      // Custom fallback if provided
      if (this.props.fallback) {
        return this.props.fallback;
      }

      // Default error UI
      return (
        <DefaultErrorFallback
          error={this.state.error}
          errorInfo={this.state.errorInfo}
          onRetry={this.handleRetry}
        />
      );
    }

    return this.props.children;
  }
}

/**
 * Higher-order component to wrap a component with an error boundary
 */
export function withErrorBoundary<P extends object>(
  WrappedComponent: React.ComponentType<P>,
  fallback?: ReactNode,
  onError?: (error: Error, errorInfo: ErrorInfo) => void
): React.FC<P> {
  return function WithErrorBoundaryWrapper(props: P) {
    return (
      <ErrorBoundary fallback={fallback} onError={onError}>
        <WrappedComponent {...props} />
      </ErrorBoundary>
    );
  };
}

/**
 * Specialized error boundaries for different contexts
 */
export const PageErrorBoundary: React.FC<{ children: ReactNode }> = ({ children }) => {
  const t = useTranslations("errors.boundary");
  return (
    <ErrorBoundary
      fallback={
        <div className="min-h-screen flex items-center justify-center bg-gray-50 dark:bg-gray-900">
          <div className="text-center">
            <h1 className="text-2xl font-bold text-gray-900 dark:text-white mb-4">
              {t("pageErrorTitle")}
            </h1>
            <p className="text-gray-600 dark:text-gray-400 mb-6">{t("pageErrorDescription")}</p>
            <button
              onClick={() => window.location.reload()}
              className="px-6 py-3 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors"
            >
              {t("reloadPage")}
            </button>
          </div>
        </div>
      }
    >
      {children}
    </ErrorBoundary>
  );
};

export const CardErrorBoundary: React.FC<{ children: ReactNode }> = ({ children }) => {
  const t = useTranslations("errors.boundary");
  return (
    <ErrorBoundary
      fallback={
        <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg p-4">
          <p className="text-sm text-red-600 dark:text-red-400">{t("sectionLoadFailed")}</p>
        </div>
      }
    >
      {children}
    </ErrorBoundary>
  );
};

export const TableErrorBoundary: React.FC<{ children: ReactNode }> = ({ children }) => {
  const t = useTranslations("errors.boundary");
  return (
    <ErrorBoundary
      fallback={
        <tr>
          <td colSpan={100} className="text-center py-8 text-red-600 dark:text-red-400">
            {t("tableLoadFailed")}
          </td>
        </tr>
      }
    >
      {children}
    </ErrorBoundary>
  );
};

export default ErrorBoundary;

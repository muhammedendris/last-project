import { Component } from "react";

export default class ErrorBoundary extends Component {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    if (this.state.failed) return <div className="mx-auto max-w-lg space-y-4 p-8" role="alert"><h1 className="text-2xl font-semibold">This view could not be displayed</h1><p>Please reload the page to try again.</p><button className="btn-primary" onClick={() => window.location.reload()}>Reload page</button></div>;
    return this.props.children;
  }
}

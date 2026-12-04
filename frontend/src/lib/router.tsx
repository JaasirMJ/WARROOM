// Minimal history-API router (DECISIONS D-18: replaces react-router-dom; five static routes only).
import { useEffect, useState, type MouseEvent, type ReactNode } from "react";

const EVENT = "warroom:navigate";

export function navigate(path: string): void {
  if (path !== window.location.pathname) {
    window.history.pushState({}, "", path);
    window.dispatchEvent(new Event(EVENT));
  }
}

export function usePath(): string {
  const [path, setPath] = useState(window.location.pathname);
  useEffect(() => {
    const update = () => setPath(window.location.pathname);
    window.addEventListener("popstate", update);
    window.addEventListener(EVENT, update);
    return () => {
      window.removeEventListener("popstate", update);
      window.removeEventListener(EVENT, update);
    };
  }, []);
  return path;
}

export function Link(props: {
  to: string;
  className?: string;
  children: ReactNode;
  ariaCurrent?: boolean;
  onNavigate?: () => void;
}) {
  const onClick = (e: MouseEvent<HTMLAnchorElement>) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
    e.preventDefault();
    props.onNavigate?.();
    navigate(props.to);
  };
  return (
    <a
      href={props.to}
      className={props.className}
      onClick={onClick}
      aria-current={props.ariaCurrent ? "page" : undefined}
    >
      {props.children}
    </a>
  );
}

import { Tag } from 'antd';
import type { PlanMode, View } from '../types';

interface AppHeaderProps {
  view: View;
  mode: PlanMode;
  onNavigate: (view: View) => void;
}

export default function AppHeader({ view, mode, onNavigate }: AppHeaderProps) {
  return (
    <header className="app-header">
      <button
        type="button"
        className="brand"
        onClick={() => onNavigate('home')}
        aria-label="返回织时首页"
      >
        <span className="brand-mark" aria-hidden="true">
          <svg viewBox="0 0 32 32" role="presentation">
            <path d="M4 8h24M4 16h24M4 24h24" />
            <path d="M9 4v24M16 4v24M23 4v24" />
          </svg>
        </span>
        <span className="brand-text">
          <strong>织时</strong>
          <em>WeaveTime</em>
        </span>
      </button>

      <nav className="main-nav" aria-label="主导航">
        <button
          type="button"
          className={view === 'home' ? 'nav-link is-active' : 'nav-link'}
          onClick={() => onNavigate('home')}
          aria-current={view === 'home' ? 'page' : undefined}
        >
          首页
        </button>
        <button
          type="button"
          className={view === 'workspace' ? 'nav-link is-active' : 'nav-link'}
          onClick={() => onNavigate('workspace')}
          aria-current={view === 'workspace' ? 'page' : undefined}
        >
          工作台
        </button>
      </nav>

      <div className="header-meta">
        <Tag className={`mock-tag${mode === 'real' ? ' real-tag' : ''}`}>
          {mode === 'mock' ? 'Mock 数据' : '真实模式'}
        </Tag>
        <span className="team-name">Y_Cubed</span>
      </div>
    </header>
  );
}

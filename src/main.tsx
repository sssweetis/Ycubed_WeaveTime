import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { ConfigProvider } from 'antd';
import './index.css';
import App from './App.tsx';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ConfigProvider
      theme={{
        token: {
          colorPrimary: '#355d54',
          colorInfo: '#355d54',
          colorText: '#1d2632',
          colorTextSecondary: '#6e7784',
          colorBorder: '#e2dccd',
          borderRadius: 10,
          fontFamily:
            "'Noto Sans SC', 'PingFang SC', 'Microsoft YaHei', system-ui, sans-serif",
        },
      }}
    >
      <App />
    </ConfigProvider>
  </StrictMode>,
);

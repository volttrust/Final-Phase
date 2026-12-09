import { createRoot } from 'react-dom/client'
import { Theme } from '@astryxdesign/core/theme'
import { neutralTheme } from '@astryxdesign/theme-neutral/built'
import './index.css'
import App from './App.tsx'

// No StrictMode around the Canvas: fiber copies it into the 3D tree, and its effect replay makes
// drei's <Html> create and drop a React root inside one commit, which loses the badges at random.
createRoot(document.getElementById('root')!).render(
  // the app has no dark design: Astryx must not follow a dark OS while the panel stays white
  <Theme theme={neutralTheme} mode="light">
    <App />
  </Theme>,
)

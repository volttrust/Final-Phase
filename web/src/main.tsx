import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'

// No StrictMode around the Canvas: fiber copies it into the 3D tree, and its effect replay makes
// drei's <Html> create and drop a React root inside one commit, which loses the badges at random.
createRoot(document.getElementById('root')!).render(<App />)

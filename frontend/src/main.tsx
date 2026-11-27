import ReactDOM from 'react-dom/client';
import App from './App';
import './styles.css';

// StrictMode removed — it double-fires effects which destroys the WebGL context
ReactDOM.createRoot(document.getElementById('root')!).render(<App />);

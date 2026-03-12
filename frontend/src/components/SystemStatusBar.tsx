import { useEffect, useState } from 'react';

interface ServiceStatus {
  backend: { status: string; message: string };
  redis: { status: string; message: string };
  graphql: { status: string; message: string };
  search_server: { status: string; message: string };
}

export function SystemStatusBar() {
  const [status, setStatus] = useState<ServiceStatus | null>(null);

  useEffect(() => {
    const checkStatus = async () => {
      try {
        const res = await fetch('http://localhost:8000/api/system/status');
        const data = await res.json();
        setStatus(data);
      } catch (err) {
        console.error('Failed to fetch status:', err);
      }
    };

    checkStatus();
    const interval = setInterval(checkStatus, 30000);
    return () => clearInterval(interval);
  }, []);

  if (!status) return null;

  return (
    <div className="fixed bottom-0 left-0 right-0 bg-gray-900 border-t border-gray-700 px-4 py-2 flex items-center gap-4 text-xs z-50">
      {Object.entries(status).map(([key, value]) => (
        <div key={key} className="flex items-center gap-2">
          <span className="text-gray-400">{key}:</span>
          <span className={value.status === 'ok' ? 'text-green-400' : 'text-red-400'}>
            {value.status === 'ok' ? '●' : '○'} {value.status}
          </span>
        </div>
      ))}
    </div>
  );
}

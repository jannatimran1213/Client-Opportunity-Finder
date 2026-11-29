import './globals.css';
import AppShell from './components/AppShell';
import { ToastProvider } from './components/ToastProvider';

export const metadata = {
  title: 'OrbiScout — AI B2B Client Discovery, Audits & Outreach',
  description: 'Discover local businesses, run automated website audits, craft personalized AI outreach, schedule meetings, and launch client sites from one workspace.',
};

export default function RootLayout({ children }) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Plus+Jakarta+Sans:wght@500;600;700;800&display=swap"
          rel="stylesheet"
        />
        <script
          dangerouslySetInnerHTML={{
            __html: `
              try {
                var theme = localStorage.getItem('theme');
                if (theme === 'light') {
                  document.documentElement.classList.remove('dark');
                } else {
                  document.documentElement.classList.add('dark');
                }
              } catch (_) {}
            `,
          }}
        />
      </head>
      <body
        className="bg-[#F7FAFC] dark:bg-[#060D17] min-h-screen text-slate-600 dark:text-slate-300 font-medium selection:bg-[#0D9488]/30 transition-colors duration-300"
        suppressHydrationWarning
      >
        <ToastProvider>
          <AppShell>{children}</AppShell>
        </ToastProvider>
      </body>
    </html>
  );
}

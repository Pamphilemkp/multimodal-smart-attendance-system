import "./globals.css";

export const metadata = {
  title: "Multimodal Smart Attendance",
  description: "Staff dashboard for RFID identification and facial verification of the scanned student.",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en" dir="ltr">
      <body>{children}</body>
    </html>
  );
}

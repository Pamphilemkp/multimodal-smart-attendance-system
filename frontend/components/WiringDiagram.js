// The two boards and the level converter, with every wire. Used by the Physical setup page.
// Pins are the project's wiring (see physical/README.md): Uno D3/D2 = SoftwareSerial TX/RX, ESP32 GPIO 1/2 = RX/TX.

export const WIRES = [
  { id: "tx", color: "#ea580c", label: "Arduino D3 (TX)", via: "converter HV1 > LV1", to: "ESP32 GPIO 1 (RX)", note: "Card number and HB signal go this way" },
  { id: "rx", color: "#2563eb", label: "ESP32 GPIO 2 (TX)", via: "converter LV2 > HV2", to: "Arduino D2 (RX)", note: "Answers and status come back this way" },
  { id: "hv", color: "#dc2626", label: "Arduino 5V", via: "", to: "converter HV", note: "High side supply" },
  { id: "lv", color: "#dc2626", label: "ESP32 3V3", via: "", to: "converter LV", note: "Low side supply (3.3 V, never 5 V)" },
  { id: "gnd", color: "#0f172a", label: "Arduino GND, ESP32 GND", via: "", to: "converter GND (both sides)", note: "All grounds joined. Without it nothing works" },
];

function Pin({ x, y, label, side = "right", color = "#334155" }) {
  const anchor = side === "right" ? "end" : "start";
  const dx = side === "right" ? -8 : 8;
  return (
    <g>
      <circle cx={x} cy={y} r="4.5" fill={color} />
      <text x={x + dx} y={y + 4} fontSize="12" textAnchor={anchor} fill="#0f172a" fontWeight="600">{label}</text>
    </g>
  );
}

export default function WiringDiagram({ highlight = "" }) {
  const dim = (id) => (highlight && highlight !== id ? 0.25 : 1);
  return (
    <svg viewBox="0 0 760 330" role="img" aria-label="Wiring: Arduino Uno to level converter to ESP32-S3" className="h-auto w-full">
      {/* Arduino */}
      <rect x="10" y="20" width="190" height="290" rx="14" fill="#e0f2fe" stroke="#0369a1" strokeWidth="2" />
      <text x="105" y="46" textAnchor="middle" fontWeight="700" fontSize="15" fill="#075985">Arduino Uno</text>
      {/* converter */}
      <rect x="290" y="20" width="180" height="290" rx="14" fill="#ede9fe" stroke="#6d28d9" strokeWidth="2" />
      <text x="380" y="46" textAnchor="middle" fontWeight="700" fontSize="15" fill="#5b21b6">Level converter</text>
      <text x="318" y="64" fontSize="11" fill="#5b21b6">HV side (5 V)</text>
      <text x="442" y="64" fontSize="11" textAnchor="end" fill="#5b21b6">LV side (3.3 V)</text>
      {/* ESP32 */}
      <rect x="560" y="20" width="190" height="290" rx="14" fill="#dcfce7" stroke="#15803d" strokeWidth="2" />
      <text x="655" y="46" textAnchor="middle" fontWeight="700" fontSize="15" fill="#166534">ESP32-S3-CAM</text>

      {/* wires: orange TX */}
      <g opacity={dim("tx")}>
        <polyline points="200,100 290,100" fill="none" stroke="#ea580c" strokeWidth="4" />
        <polyline points="470,100 560,100" fill="none" stroke="#ea580c" strokeWidth="4" />
      </g>
      <g opacity={dim("rx")}>
        <polyline points="200,150 290,150" fill="none" stroke="#2563eb" strokeWidth="4" />
        <polyline points="470,150 560,150" fill="none" stroke="#2563eb" strokeWidth="4" />
      </g>
      <g opacity={dim("hv")}>
        <polyline points="200,205 290,205" fill="none" stroke="#dc2626" strokeWidth="4" />
      </g>
      <g opacity={dim("lv")}>
        <polyline points="470,205 560,205" fill="none" stroke="#dc2626" strokeWidth="4" />
      </g>
      <g opacity={dim("gnd")}>
        <polyline points="200,260 290,260" fill="none" stroke="#0f172a" strokeWidth="4" />
        <polyline points="470,260 560,260" fill="none" stroke="#0f172a" strokeWidth="4" />
      </g>

      {/* Arduino pins (right edge) */}
      <Pin x="200" y="100" label="D3 (TX)" />
      <Pin x="200" y="150" label="D2 (RX)" />
      <Pin x="200" y="205" label="5V" />
      <Pin x="200" y="260" label="GND" />
      {/* converter HV pins (left edge) */}
      <Pin x="290" y="100" label="HV1" side="left" />
      <Pin x="290" y="150" label="HV2" side="left" />
      <Pin x="290" y="205" label="HV" side="left" />
      <Pin x="290" y="260" label="GND" side="left" />
      {/* converter LV pins (right edge) */}
      <Pin x="470" y="100" label="LV1" />
      <Pin x="470" y="150" label="LV2" />
      <Pin x="470" y="205" label="LV" />
      <Pin x="470" y="260" label="GND" />
      {/* ESP32 pins (left edge) */}
      <Pin x="560" y="100" label="GPIO 1 (RX)" side="left" />
      <Pin x="560" y="150" label="GPIO 2 (TX)" side="left" />
      <Pin x="560" y="205" label="3V3" side="left" />
      <Pin x="560" y="260" label="GND" side="left" />

      <text x="245" y="92" textAnchor="middle" fontSize="11" fill="#9a3412">TX to RX</text>
      <text x="245" y="142" textAnchor="middle" fontSize="11" fill="#1d4ed8">RX from TX</text>
      <text x="380" y="298" textAnchor="middle" fontSize="11" fill="#475569">Power everything off while wiring</text>
    </svg>
  );
}

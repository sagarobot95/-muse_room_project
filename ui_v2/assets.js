/* ==========================================================================
   MUSE ROOM - Flat-Shaded Isometric Hardware Vector Artwork (Inline SVGs)
   Zero brand clutter, strict 1.5px #141517 strokes, hard-edged planes.
   ========================================================================== */

window.MUSE_SVG = {
  // Four-point sparkle icon for AI Chat module
  sparkle(size = 20) {
    return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      <path d="M12 1.5L14.6 9.4L22.5 12L14.6 14.6L12 22.5L9.4 14.6L1.5 12L9.4 9.4L12 1.5Z"/>
    </svg>`;
  },

  // Top-right suspended 1/4" TRS patch cable plug
  patchCable() {
    return `<svg width="34" height="118" viewBox="0 0 34 118" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      <!-- Cable lead -->
      <rect x="14.5" y="0" width="5" height="44" fill="#141517"/>
      <!-- Strain relief boot -->
      <path d="M12 42H22L21 54H13L12 42Z" fill="#232528" stroke="#141517" stroke-width="1.5" stroke-linejoin="round"/>
      <line x1="12.5" y1="46" x2="21.5" y2="46" stroke="#141517" stroke-width="1"/>
      <line x1="12.8" y1="50" x2="21.2" y2="50" stroke="#141517" stroke-width="1"/>
      <!-- Metal barrel housing with Signal Orange collar -->
      <rect x="10" y="54" width="14" height="30" rx="2" fill="#EAE8E3" stroke="#141517" stroke-width="1.5"/>
      <rect x="10" y="58" width="14" height="5" fill="#EB4D28" stroke="#141517" stroke-width="1"/>
      <rect x="19" y="55" width="4" height="28" fill="#C2C7CC"/>
      <!-- Collar nut -->
      <rect x="12" y="84" width="10" height="4" fill="#C2C7CC" stroke="#141517" stroke-width="1.3"/>
      <!-- TRS Sleeve -->
      <rect x="14" y="88" width="6" height="12" fill="#DCE1E5" stroke="#141517" stroke-width="1.3"/>
      <!-- Ring insulator -->
      <rect x="14" y="100" width="6" height="2.2" fill="#141517"/>
      <!-- Ring -->
      <rect x="14" y="102.2" width="6" height="4.5" fill="#DCE1E5" stroke="#141517" stroke-width="1.2"/>
      <!-- Tip insulator -->
      <rect x="14" y="106.7" width="6" height="2" fill="#141517"/>
      <!-- Tip cone -->
      <path d="M13.2 108.7H20.8L20 112.5L17 116L14 112.5L13.2 108.7Z" fill="#DCE1E5" stroke="#141517" stroke-width="1.3" stroke-linejoin="round"/>
    </svg>`;
  },

  // Dynamic Broadcast Microphone on Boom Mount (VOCAL)
  vocalMic() {
    return `<svg class="node-svg" viewBox="0 0 240 165" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      <!-- Boom arm vertical mount -->
      <rect x="104" y="2" width="22" height="28" rx="2" fill="#3D4248" stroke="#141517" stroke-width="1.8"/>
      <rect x="118" y="2" width="8" height="28" fill="#232528" stroke="#141517" stroke-width="1.2"/>
      <rect x="110" y="30" width="10" height="22" fill="#232528" stroke="#141517" stroke-width="1.6"/>
      <!-- Yoke tightening bracket -->
      <rect x="128" y="20" width="12" height="14" rx="2" fill="#232528" stroke="#141517" stroke-width="1.6"/>
      <path d="M98 48L106 48L106 72L98 72Z" fill="#232528" stroke="#141517" stroke-width="1.5"/>
      <path d="M124 46L134 46L134 86L124 86Z" fill="#232528" stroke="#141517" stroke-width="1.5"/>

      <!-- Angled mic body assembly -->
      <g transform="rotate(18 116 94)">
        <!-- XLR rear jumper loop -->
        <path d="M28 96C16 106 44 128 96 122" stroke="#141517" stroke-width="4" stroke-linecap="round"/>
        <path d="M28 96C16 106 44 128 96 122" stroke="#34383E" stroke-width="1.5" stroke-linecap="round"/>

        <!-- Main cylindrical body -->
        <rect x="24" y="66" width="112" height="52" rx="4" fill="#2B2E33" stroke="#141517" stroke-width="2"/>
        <!-- Hard-edged shade plane -->
        <rect x="25" y="96" width="110" height="21" rx="2" fill="#1D1F23"/>
        <!-- Subtle top highlight bevel -->
        <rect x="26" y="68" width="108" height="6" fill="#3B4047"/>

        <!-- Silk-screened VOCAL label -->
        <text x="38" y="96" fill="#111214" font-family="Inter, sans-serif" font-weight="800" font-size="14" letter-spacing="1.2">VOCAL</text>
        <text x="37" y="95" fill="#7D858E" font-family="Inter, sans-serif" font-weight="800" font-size="14" letter-spacing="1.2" opacity="0.8">VOCAL</text>

        <!-- Center ring seam + yoke pivot screws -->
        <rect x="112" y="66" width="10" height="52" fill="#232528" stroke="#141517" stroke-width="1.5"/>
        <circle cx="117" cy="92" r="5" fill="#4C5259" stroke="#141517" stroke-width="1.3"/>

        <!-- Foam windscreen capsule -->
        <path d="M136 69H198C210 69 216 78 216 92C216 106 210 115 198 115H136V69Z" fill="#202226" stroke="#141517" stroke-width="2"/>
        <path d="M137 97H214C212 108 206 114 198 114H137V97Z" fill="#17191C"/>
        <!-- Grille texture lines -->
        <line x1="150" y1="69" x2="150" y2="115" stroke="#141517" stroke-width="1.2" opacity="0.5"/>
        <line x1="168" y1="69" x2="168" y2="115" stroke="#141517" stroke-width="1.2" opacity="0.5"/>
        <!-- Accent ring on collar -->
        <rect x="131" y="68" width="5" height="48" fill="#3D4249" stroke="#141517" stroke-width="1.2"/>

        <!-- Rear XLR jack cap -->
        <rect x="14" y="83" width="10" height="18" rx="1.5" fill="#232528" stroke="#141517" stroke-width="1.5"/>
      </g>

      <!-- Upper yoke curved strap -->
      <path d="M100 50C100 36 132 36 132 50" stroke="#141517" stroke-width="6" stroke-linecap="round"/>
      <path d="M100 50C100 36 132 36 132 50" stroke="#363A40" stroke-width="2.5" stroke-linecap="round"/>
    </svg>`;
  },

  // Isometric Combo Guitar Amplifier + Leaning Cream Electric Guitar
  electricRig() {
    return `<svg class="node-svg" viewBox="0 0 360 320" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      <defs>
        <pattern id="amp-weave" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="skewY(22)">
          <rect width="6" height="6" fill="#C4B9A3"/>
          <path d="M0 3H6M3 0V6" stroke="#8C806B" stroke-width="0.9"/>
        </pattern>
      </defs>

      <!-- ===== ISOMETRIC COMBO AMP ===== -->
      <!-- Ground contact shadow (flat hard edge) -->
      <polygon points="10,248 168,312 246,274 88,210" fill="#141517" opacity="0.16"/>

      <!-- Left side face -->
      <polygon points="14,132 92,94 92,208 14,244" fill="#1E2024" stroke="#141517" stroke-width="2" stroke-linejoin="round"/>
      <!-- Top cabinet face -->
      <polygon points="14,132 92,94 242,148 164,192" fill="#2A2D32" stroke="#141517" stroke-width="2" stroke-linejoin="round"/>
      <!-- Front cabinet face -->
      <polygon points="14,132 164,192 164,306 14,244" fill="#232528" stroke="#141517" stroke-width="2" stroke-linejoin="round"/>
      <!-- Right side face (partially behind guitar) -->
      <polygon points="164,192 242,148 242,262 164,306" fill="#1A1C1F" stroke="#141517" stroke-width="2" stroke-linejoin="round"/>

      <!-- Gold/Brass recessed control plate on top -->
      <polygon points="48,125 96,102 224,149 176,174" fill="#D5A645" stroke="#141517" stroke-width="1.6" stroke-linejoin="round"/>
      <polygon points="48,125 176,174 176,181 48,132" fill="#A9802D" stroke="#141517" stroke-width="1.3" stroke-linejoin="round"/>
      <!-- Control knobs -->
      <ellipse cx="78" cy="121" rx="5.5" ry="4" fill="#232528" stroke="#141517" stroke-width="1.2"/>
      <ellipse cx="95" cy="127" rx="5.5" ry="4" fill="#232528" stroke="#141517" stroke-width="1.2"/>
      <ellipse cx="112" cy="134" rx="5.5" ry="4" fill="#232528" stroke="#141517" stroke-width="1.2"/>
      <ellipse cx="132" cy="141" rx="5.5" ry="4" fill="#232528" stroke="#141517" stroke-width="1.2"/>
      <ellipse cx="149" cy="148" rx="5.5" ry="4" fill="#232528" stroke="#141517" stroke-width="1.2"/>
      <ellipse cx="166" cy="154" rx="5.5" ry="4" fill="#232528" stroke="#141517" stroke-width="1.2"/>
      <!-- Orange power indicator jewel -->
      <circle cx="192" cy="156" r="4" fill="#EB4D28" stroke="#141517" stroke-width="1.2"/>
      <!-- Toggle switches -->
      <line x1="181" y1="158" x2="184" y2="147" stroke="#EAE8E3" stroke-width="2.5" stroke-linecap="round"/>

      <!-- Leather carry handle on top -->
      <polygon points="75,134 102,122 108,125 81,137" fill="#16181B" stroke="#141517" stroke-width="1.3"/>
      <polygon points="154,165 181,153 187,156 160,168" fill="#16181B" stroke="#141517" stroke-width="1.3"/>
      <path d="M88 128C108 112 146 126 168 158" stroke="#141517" stroke-width="12" stroke-linecap="round"/>
      <path d="M88 128C108 112 146 126 168 158" stroke="#303339" stroke-width="7" stroke-linecap="round"/>

      <!-- Speaker grille cloth with gold piping -->
      <polygon points="24,148 154,200 154,292 24,238" fill="url(#amp-weave)" stroke="#D5A645" stroke-width="2.5" stroke-linejoin="round"/>
      <polygon points="22,146 156,199 156,294 22,239" fill="none" stroke="#141517" stroke-width="1.5" stroke-linejoin="round"/>

      <!-- White raised "Electric Guitar" script label -->
      <g transform="translate(88 220) rotate(22) skewX(-6)">
        <text x="0" y="0" text-anchor="middle" fill="#141517" font-family="Georgia, serif" font-style="italic" font-weight="700" font-size="18" stroke="#141517" stroke-width="2.5" stroke-linejoin="round">Electric Guitar</text>
        <text x="0" y="0" text-anchor="middle" fill="#EAE8E3" font-family="Georgia, serif" font-style="italic" font-weight="700" font-size="18">Electric Guitar</text>
      </g>

      <!-- Rubber feet -->
      <ellipse cx="32" cy="254" rx="7" ry="4" fill="#141517"/>
      <ellipse cx="152" cy="304" rx="8" ry="4.5" fill="#141517"/>
      <ellipse cx="228" cy="268" rx="7" ry="4" fill="#141517"/>

      <!-- ===== LEANING CREAM ELECTRIC GUITAR ===== -->
      <g transform="translate(242, 16) rotate(-7)">
        <!-- Headstock -->
        <path d="M-8 0C-14 0 -17 10 -15 24C-14 33 -12 41 -11 49L-3 49L3 18C5 10 0 0 -8 0Z" fill="#DFC092" stroke="#141517" stroke-width="1.7" stroke-linejoin="round"/>
        <!-- 6 tuning pegs -->
        <circle cx="-18" cy="9" r="2.6" fill="#EAE8E3" stroke="#141517" stroke-width="1.2"/>
        <circle cx="-18" cy="17" r="2.6" fill="#EAE8E3" stroke="#141517" stroke-width="1.2"/>
        <circle cx="-17.5" cy="25" r="2.6" fill="#EAE8E3" stroke="#141517" stroke-width="1.2"/>
        <circle cx="-17" cy="33" r="2.6" fill="#EAE8E3" stroke="#141517" stroke-width="1.2"/>
        <circle cx="-16" cy="40" r="2.6" fill="#EAE8E3" stroke="#141517" stroke-width="1.2"/>
        <circle cx="-15" cy="47" r="2.6" fill="#EAE8E3" stroke="#141517" stroke-width="1.2"/>

        <!-- Maple neck + fretboard -->
        <path d="M-11 49L0 49L4 176L-15 176L-11 49Z" fill="#E3C395" stroke="#141517" stroke-width="1.6"/>
        <!-- Fret lines -->
        <line x1="-10.8" y1="62" x2="0.4" y2="62" stroke="#5A4B38" stroke-width="1"/>
        <line x1="-11.3" y1="76" x2="0.8" y2="76" stroke="#5A4B38" stroke-width="1"/>
        <line x1="-11.8" y1="90" x2="1.2" y2="90" stroke="#5A4B38" stroke-width="1"/>
        <line x1="-12.3" y1="104" x2="1.7" y2="104" stroke="#5A4B38" stroke-width="1"/>
        <line x1="-12.8" y1="118" x2="2.2" y2="118" stroke="#5A4B38" stroke-width="1"/>
        <line x1="-13.3" y1="132" x2="2.7" y2="132" stroke="#5A4B38" stroke-width="1"/>
        <line x1="-13.8" y1="146" x2="3.2" y2="146" stroke="#5A4B38" stroke-width="1"/>
        <line x1="-14.2" y1="160" x2="3.6" y2="160" stroke="#5A4B38" stroke-width="1"/>
        <!-- Dot inlays -->
        <circle cx="-5.2" cy="83" r="1.4" fill="#141517"/>
        <circle cx="-5.2" cy="111" r="1.4" fill="#141517"/>
        <circle cx="-5.2" cy="139" r="1.4" fill="#141517"/>

        <!-- Solid-body double cutaway (Cream) -->
        <!-- Side thickness -->
        <path d="M-24 166C-36 170 -38 202 -30 220C-46 236 -50 268 -36 286C-22 304 20 306 38 286C52 270 48 238 30 218C38 200 32 174 20 176C12 177 10 186 2 186L-14 186C-18 186 -16 164 -24 166Z" fill="#D2CCB9" stroke="#141517" stroke-width="1.8" transform="translate(-5, 3)"/>
        <!-- Front face -->
        <path d="M-24 166C-36 170 -38 202 -30 220C-46 236 -50 268 -36 286C-22 304 20 306 38 286C52 270 48 238 30 218C38 200 32 174 20 176C12 177 10 186 2 186L-14 186C-18 186 -16 164 -24 166Z" fill="#F2EBD9" stroke="#141517" stroke-width="2" stroke-linejoin="round"/>

        <!-- Pickguard -->
        <path d="M-15 186L5 186C14 188 22 200 26 218C34 224 38 244 26 266C18 280 -10 282 -18 272C-22 256 -22 232 -18 214Z" fill="#FAF8F2" stroke="#141517" stroke-width="1.3"/>

        <!-- 3 single-coil pickups -->
        <rect x="-15" y="196" width="21" height="5.5" rx="2.5" fill="#E8E4DA" stroke="#141517" stroke-width="1.1"/>
        <rect x="-15" y="213" width="21" height="5.5" rx="2.5" fill="#E8E4DA" stroke="#141517" stroke-width="1.1"/>
        <rect x="-14" y="230" width="21" height="5.5" rx="2.5" fill="#E8E4DA" stroke="#141517" stroke-width="1.1" transform="rotate(-12 -4 233)"/>

        <!-- Bridge -->
        <rect x="-18" y="246" width="26" height="14" rx="1.5" fill="#C2C7CC" stroke="#141517" stroke-width="1.4"/>
        <line x1="-16" y1="252" x2="6" y2="252" stroke="#141517" stroke-width="1"/>

        <!-- Strings -->
        <line x1="-8.5" y1="18" x2="-12" y2="250" stroke="#7A7F86" stroke-width="0.6"/>
        <line x1="-6.8" y1="24" x2="-8" y2="250" stroke="#7A7F86" stroke-width="0.6"/>
        <line x1="-5" y1="30" x2="-4" y2="250" stroke="#7A7F86" stroke-width="0.6"/>
        <line x1="-3.3" y1="36" x2="0" y2="250" stroke="#7A7F86" stroke-width="0.6"/>
        <line x1="-1.6" y1="42" x2="4" y2="250" stroke="#7A7F86" stroke-width="0.6"/>

        <!-- 3 control knobs + selector switch -->
        <circle cx="14" cy="256" r="4.5" fill="#EAE8E3" stroke="#141517" stroke-width="1.2"/>
        <circle cx="22" cy="268" r="4.5" fill="#EAE8E3" stroke="#141517" stroke-width="1.2"/>
        <circle cx="12" cy="276" r="4.5" fill="#EAE8E3" stroke="#141517" stroke-width="1.2"/>
        <line x1="20" y1="240" x2="26" y2="248" stroke="#141517" stroke-width="2" stroke-linecap="round"/>

        <!-- Output jack plate -->
        <ellipse cx="-2" cy="285" rx="7" ry="3.5" fill="#C2C7CC" stroke="#141517" stroke-width="1.2" transform="rotate(-14 -2 285)"/>
      </g>
    </svg>`;
  },

  // Dual X-Y Stereo Condenser Mic Crown for the Center Portable Mixer
  mixerXYCrown() {
    return `<svg class="node-svg" viewBox="0 0 220 96" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      <!-- Left condenser capsule -->
      <g transform="translate(80, 56) rotate(-38)">
        <rect x="-15" y="-50" width="30" height="32" rx="4" fill="#D8DCE0" stroke="#141517" stroke-width="1.8"/>
        <line x1="-15" y1="-41" x2="15" y2="-41" stroke="#141517" stroke-width="1.4"/>
        <line x1="-15" y1="-32" x2="15" y2="-32" stroke="#141517" stroke-width="1.4"/>
        <line x1="-7" y1="-50" x2="-7" y2="-18" stroke="#141517" stroke-width="1.1"/>
        <line x1="7" y1="-50" x2="7" y2="-18" stroke="#141517" stroke-width="1.1"/>
        <!-- Signal Orange accent collar -->
        <rect x="-16" y="-18" width="32" height="6" rx="1" fill="#EB4D28" stroke="#141517" stroke-width="1.4"/>
        <!-- Collar stem -->
        <rect x="-13" y="-12" width="26" height="16" fill="#4C525A" stroke="#141517" stroke-width="1.6"/>
        <rect x="-17" y="4" width="34" height="14" rx="2" fill="#2A2E33" stroke="#141517" stroke-width="1.6"/>
      </g>

      <!-- Right condenser capsule -->
      <g transform="translate(140, 56) rotate(38)">
        <rect x="-15" y="-50" width="30" height="32" rx="4" fill="#D8DCE0" stroke="#141517" stroke-width="1.8"/>
        <line x1="-15" y1="-41" x2="15" y2="-41" stroke="#141517" stroke-width="1.4"/>
        <line x1="-15" y1="-32" x2="15" y2="-32" stroke="#141517" stroke-width="1.4"/>
        <line x1="-7" y1="-50" x2="-7" y2="-18" stroke="#141517" stroke-width="1.1"/>
        <line x1="7" y1="-50" x2="7" y2="-18" stroke="#141517" stroke-width="1.1"/>
        <!-- Signal Orange accent collar -->
        <rect x="-16" y="-18" width="32" height="6" rx="1" fill="#EB4D28" stroke="#141517" stroke-width="1.4"/>
        <!-- Collar stem -->
        <rect x="-13" y="-12" width="26" height="16" fill="#4C525A" stroke="#141517" stroke-width="1.6"/>
        <rect x="-17" y="4" width="34" height="14" rx="2" fill="#2A2E33" stroke="#141517" stroke-width="1.6"/>
      </g>
    </svg>`;
  },

  // 6-String Sunburst Acoustic Guitar on A-Frame Floor Stand
  acousticGuitar() {
    return `<svg class="node-svg" viewBox="0 0 185 268" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      <defs>
        <radialGradient id="sunburst" cx="50%" cy="56%" r="54%">
          <stop offset="0%" stop-color="#D4742C"/>
          <stop offset="52%" stop-color="#8A3414"/>
          <stop offset="86%" stop-color="#2E120A"/>
          <stop offset="100%" stop-color="#190B07"/>
        </radialGradient>
      </defs>

      <!-- Tubular A-Frame Stand Legs -->
      <path d="M58 228L44 260M127 228L141 260" stroke="#141517" stroke-width="7" stroke-linecap="round"/>
      <path d="M58 228L44 260M127 228L141 260" stroke="#9AA3AC" stroke-width="3.5" stroke-linecap="round"/>
      <rect x="44" y="232" width="12" height="7" rx="2" fill="#232528" stroke="#141517" stroke-width="1.3"/>
      <rect x="129" y="232" width="12" height="7" rx="2" fill="#232528" stroke="#141517" stroke-width="1.3"/>

      <!-- Headstock -->
      <path d="M81 4H104L101 38H84L81 4Z" fill="#1D1D20" stroke="#141517" stroke-width="1.6" stroke-linejoin="round"/>
      <!-- 3+3 tuning pegs -->
      <rect x="75" y="9" width="6" height="3.5" rx="1" fill="#C2C7CC" stroke="#141517" stroke-width="1"/>
      <rect x="76" y="18" width="6" height="3.5" rx="1" fill="#C2C7CC" stroke="#141517" stroke-width="1"/>
      <rect x="77" y="27" width="6" height="3.5" rx="1" fill="#C2C7CC" stroke="#141517" stroke-width="1"/>
      <rect x="104" y="9" width="6" height="3.5" rx="1" fill="#C2C7CC" stroke="#141517" stroke-width="1"/>
      <rect x="103" y="18" width="6" height="3.5" rx="1" fill="#C2C7CC" stroke="#141517" stroke-width="1"/>
      <rect x="102" y="27" width="6" height="3.5" rx="1" fill="#C2C7CC" stroke="#141517" stroke-width="1"/>

      <!-- Neck / Fretboard -->
      <path d="M85 38H100L103 148H82L85 38Z" fill="#232120" stroke="#141517" stroke-width="1.6"/>
      <!-- Frets -->
      <g stroke="#B8BCC0" stroke-width="0.9">
        <line x1="84.5" y1="50" x2="100.5" y2="50"/>
        <line x1="84" y1="64" x2="101" y2="64"/>
        <line x1="83.6" y1="78" x2="101.4" y2="78"/>
        <line x1="83.2" y1="92" x2="101.8" y2="92"/>
        <line x1="82.8" y1="106" x2="102.2" y2="106"/>
        <line x1="82.4" y1="120" x2="102.6" y2="120"/>
        <line x1="82.1" y1="134" x2="102.9" y2="134"/>
      </g>

      <!-- Sunburst Acoustic Body with cutaway -->
      <path d="M82 114C62 116 49 130 50 148C51 160 58 168 58 176C58 184 42 198 42 218C42 246 66 258 92.5 258C119 258 143 246 143 218C143 198 127 184 127 176C127 166 135 154 134 138C133 128 124 124 118 129C113 133 108 134 103 128L102 114H82Z" fill="url(#sunburst)" stroke="#141517" stroke-width="2" stroke-linejoin="round"/>
      <!-- Cream binding highlight line -->
      <path d="M82 117C64 119 52 132 53 148C54 159 61 167 61 176C61 185 45 198 45 217C45 243 68 255 92.5 255C117 255 140 243 140 217C140 198 124 185 124 176C124 166 132 154 131 139C130 131 124 128 119 132C113 137 107 137 102 130" stroke="#EAE8E3" stroke-width="1" fill="none" opacity="0.55"/>

      <!-- Soundhole + Rosette -->
      <circle cx="92.5" cy="166" r="17.5" fill="none" stroke="#EAE8E3" stroke-width="1.3" opacity="0.7"/>
      <circle cx="92.5" cy="166" r="14.5" fill="#181210" stroke="#141517" stroke-width="1.5"/>

      <!-- Tortoise pickguard -->
      <path d="M108 159C120 163 128 178 123 191C118 197 106 196 104 188C109 180 111 170 108 159Z" fill="#2A120C" stroke="#141517" stroke-width="1.2"/>

      <!-- Bridge & saddle -->
      <path d="M72 206H113L110 216H75L72 206Z" fill="#1D1614" stroke="#141517" stroke-width="1.4"/>
      <line x1="77" y1="209.5" x2="108" y2="209.5" stroke="#EAE8E3" stroke-width="1.8"/>
      <!-- Bridge pins -->
      <g fill="#EAE8E3">
        <circle cx="80" cy="213.5" r="1.2"/><circle cx="85" cy="213.5" r="1.2"/><circle cx="90" cy="213.5" r="1.2"/>
        <circle cx="95" cy="213.5" r="1.2"/><circle cx="100" cy="213.5" r="1.2"/><circle cx="105" cy="213.5" r="1.2"/>
      </g>

      <!-- 6 Strings -->
      <g stroke="#EAE8E3" stroke-width="0.6" opacity="0.65">
        <line x1="86.5" y1="36" x2="80" y2="210"/>
        <line x1="89" y1="36" x2="85" y2="210"/>
        <line x1="91.5" y1="36" x2="90" y2="210"/>
        <line x1="93.5" y1="36" x2="95" y2="210"/>
        <line x1="96" y1="36" x2="100" y2="210"/>
        <line x1="98.5" y1="36" x2="105" y2="210"/>
      </g>
    </svg>`;
  },

  // Signal flow overlay diagram (shown when HELP overlay is toggled)
  signalFlowOverlay() {
    return `<svg class="signal-flow-layer" id="signal-flow-layer" viewBox="0 0 1000 560" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <marker id="arrow-orange" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="#EB4D28"/>
        </marker>
      </defs>
      <!-- Vocal -> Mixer Ch 3 -->
      <path d="M 245 140 C 315 140, 315 245, 370 245" fill="none" stroke="#EB4D28" stroke-width="2.5" stroke-dasharray="6 5" marker-end="url(#arrow-orange)"/>
      <rect x="275" y="122" width="66" height="18" rx="2" fill="#141517"/>
      <text x="308" y="134" fill="#EB4D28" font-family="Space Mono, monospace" font-size="9" font-weight="700" text-anchor="middle">XLR IN 3</text>

      <!-- Electric -> Mixer Ch 4 -->
      <path d="M 285 420 C 325 420, 325 340, 370 340" fill="none" stroke="#EB4D28" stroke-width="2.5" stroke-dasharray="6 5" marker-end="url(#arrow-orange)"/>
      <rect x="290" y="395" width="66" height="18" rx="2" fill="#141517"/>
      <text x="323" y="407" fill="#EB4D28" font-family="Space Mono, monospace" font-size="9" font-weight="700" text-anchor="middle">XLR IN 4</text>

      <!-- Acoustic -> Mixer Ch 5/6 -->
      <path d="M 760 170 C 700 170, 690 250, 635 250" fill="none" stroke="#EB4D28" stroke-width="2.5" stroke-dasharray="6 5" marker-end="url(#arrow-orange)"/>
      <rect x="662" y="150" width="76" height="18" rx="2" fill="#141517"/>
      <text x="700" y="162" fill="#EB4D28" font-family="Space Mono, monospace" font-size="9" font-weight="700" text-anchor="middle">TRS IN 5/6</text>

      <!-- BEATS -> Mixer USB -->
      <path d="M 735 430 C 680 430, 675 350, 635 350" fill="none" stroke="#EB4D28" stroke-width="2.5" stroke-dasharray="6 5" marker-end="url(#arrow-orange)"/>
      <rect x="655" y="410" width="78" height="18" rx="2" fill="#141517"/>
      <text x="694" y="422" fill="#EB4D28" font-family="Space Mono, monospace" font-size="9" font-weight="700" text-anchor="middle">USB STEREO</text>
    </svg>`;
  }
};

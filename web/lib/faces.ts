/**
 * The drawn faces from the Callback v2 wireframes: 9 people x 6 expressions, plus the player's two.
 * Split into parts so only the expression changes and the head can tilt. Drawn on a 120 x 120 grid.
 */
import type { FaceExpression, FaceId } from "./characters";

export interface FaceArt {
  bg: string;
  hairBack: string;
  body: string;
  head: string;
  /** Drawn over the expression: glasses, earrings, a moustache. */
  overFace: string;
  expressions: Record<FaceExpression, { eyes: string; rest: string }>;
}

export const FACES: Record<FaceId, FaceArt> = {
  "meera": {
    "bg": "#3B4A5E",
    "hairBack": "<path d=\"M33 62c-3-30 10-44 28-44s30 14 27 44c-1 12 2 20 4 26H29c3-7 5-14 4-26z\" fill=\"#15110F\"/>",
    "body": "<path d=\"M14 124c2-24 18-33 46-33s44 9 46 33z\" fill=\"#8FB8A4\"/><path d=\"M51 74h18v20c0 5-4 9-9 9s-9-4-9-9z\" fill=\"#B57B57\"/><path d=\"M46 94l14 22 14-22\" fill=\"none\" stroke=\"#1E3A2F\" stroke-width=\"3\"/>",
    "head": "<path d=\"M42 50c0-14 7-22 18-22s18 8 18 22c0 17-8 30-18 30S42 67 42 50z\" fill=\"#C98E68\"/><path d=\"M41 52c0-17 8-25 19-25s20 8 20 25c-5-3-9-9-11-15-6 8-17 12-28 15z\" fill=\"#15110F\"/>",
    "overFace": "",
    "expressions": {
      "listening": {
        "eyes": "<circle cx=\"52.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"67.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M54 67c4 3.5 8 3.5 12 0\" fill=\"none\" stroke=\"#7E4A34\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "unmoved": {
        "eyes": "<g><circle cx=\"54.7\" cy=\"53\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"69.7\" cy=\"53\" r=\"1.9\" fill=\"#15110F\"/></g>",
        "rest": "<path d=\"M55 68.5h9\" fill=\"none\" stroke=\"#7E4A34\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "hurt": {
        "eyes": "<g><circle cx=\"50.1\" cy=\"55.6\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"65.1\" cy=\"55.6\" r=\"1.9\" fill=\"#15110F\"/></g>",
        "rest": "<path d=\"M49.5 50.8l5.5 0.9M70.5 50.8l-5.5 0.9\" fill=\"none\" stroke=\"#15110F\" stroke-width=\"1.7\" stroke-linecap=\"round\"/><path d=\"M55 69.5c3-2.2 7-2.2 10 0\" fill=\"none\" stroke=\"#7E4A34\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "surprised": {
        "eyes": "<g><circle cx=\"52.5\" cy=\"54.6\" r=\"2.5\" fill=\"#15110F\"/><circle cx=\"67.5\" cy=\"54.6\" r=\"2.5\" fill=\"#15110F\"/></g>",
        "rest": "<path d=\"M49.5 49.8c1.5-1.8 4-1.8 5.5-0.6M65 48.2c1.5-1.5 4-1.5 5.5 0.3\" fill=\"none\" stroke=\"#15110F\" stroke-width=\"1.7\" stroke-linecap=\"round\"/><ellipse cx=\"60\" cy=\"69\" rx=\"2.6\" ry=\"3\" fill=\"#7E4A34\"/>"
      },
      "won_over": {
        "eyes": "<path d=\"M49.5 55.8c1.5-2.6 4.5-2.6 6 0M64.5 55.8c1.5-2.6 4.5-2.6 6 0\" fill=\"none\" stroke=\"#15110F\" stroke-width=\"1.7\" stroke-linecap=\"round\"/>",
        "rest": "<path d=\"M52.5 66c4.5 6 10.5 6 15 0z\" fill=\"#7E4A34\"/>"
      },
      "pleased": {
        "eyes": "<g><circle cx=\"52.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"67.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/></g>",
        "rest": "<path d=\"M53 66.5c4.5 4.8 9.5 4.8 14 0\" fill=\"none\" stroke=\"#7E4A34\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      }
    }
  },
  "papa": {
    "bg": "#51435A",
    "hairBack": "",
    "body": "<path d=\"M10 124c2-25 20-34 50-34s48 9 50 34z\" fill=\"#D8C6A6\"/><path d=\"M40 91l20 33 20-33 9 4-8 29H39l-8-29z\" fill=\"#8C4A44\"/><path d=\"M50 74h20v19l-10 10-10-10z\" fill=\"#9E6844\"/>",
    "head": "<circle cx=\"37\" cy=\"56\" r=\"5.5\" fill=\"#B0784F\"/><circle cx=\"83\" cy=\"56\" r=\"5.5\" fill=\"#B0784F\"/><path d=\"M38 50c0-15 9-24 22-24s22 9 22 24c0 19-9 32-22 32S38 69 38 50z\" fill=\"#B9805A\"/><path d=\"M36 52c-3-21 8-33 25-33 15 0 26 11 23 33-2-6-4-11-7-15-9 2-23 1-31-3-4 5-8 11-10 18z\" fill=\"#3B3532\"/><path d=\"M36 52c0-6 2-10 5-14l1 12zM84 52c0-6-2-10-5-14l-1 12z\" fill=\"#8E8781\"/><g fill=\"none\" stroke=\"#1C1715\" stroke-width=\"2.6\"><rect x=\"42\" y=\"49\" width=\"15\" height=\"12\" rx=\"4\"/><rect x=\"63\" y=\"49\" width=\"15\" height=\"12\" rx=\"4\"/><path d=\"M57 54h6\"/></g>",
    "overFace": "<path d=\"M60 66c-4-3-12-2-16 6 6 1 12 1 16-2 4 3 10 3 16 2-4-8-12-9-16-6z\" fill=\"#3B3532\"/>",
    "expressions": {
      "listening": {
        "eyes": "<circle cx=\"49.5\" cy=\"55.5\" r=\"1.9\" fill=\"#1C1715\"/><circle cx=\"70.5\" cy=\"55.5\" r=\"1.9\" fill=\"#1C1715\"/>",
        "rest": "<path d=\"M43 45l12-2M77 45l-12-2\" stroke=\"#3B3532\" stroke-width=\"3\" stroke-linecap=\"round\"/>"
      },
      "unmoved": {
        "eyes": "<circle cx=\"51.3\" cy=\"53.9\" r=\"1.9\" fill=\"#1C1715\"/><circle cx=\"72.3\" cy=\"53.9\" r=\"1.9\" fill=\"#1C1715\"/>",
        "rest": "<path d=\"M43 43.5h12M77 43.5h-12\" fill=\"none\" stroke=\"#3B3532\" stroke-width=\"3\" stroke-linecap=\"round\"/><path d=\"M55 75.5h10\" fill=\"none\" stroke=\"#6B3B28\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "hurt": {
        "eyes": "<circle cx=\"47.7\" cy=\"56.1\" r=\"1.9\" fill=\"#1C1715\"/><circle cx=\"68.7\" cy=\"56.1\" r=\"1.9\" fill=\"#1C1715\"/>",
        "rest": "<path d=\"M43 42l12 3.5M77 42l-12 3.5\" fill=\"none\" stroke=\"#3B3532\" stroke-width=\"3\" stroke-linecap=\"round\"/><path d=\"M54.5 77c3-2.6 8-2.6 11 0\" fill=\"none\" stroke=\"#6B3B28\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "surprised": {
        "eyes": "<circle cx=\"49.5\" cy=\"55.5\" r=\"2.6\" fill=\"#1C1715\"/><circle cx=\"70.5\" cy=\"55.5\" r=\"2.6\" fill=\"#1C1715\"/>",
        "rest": "<path d=\"M43 41.5l12-2.5M77 41.5l-12-2.5\" fill=\"none\" stroke=\"#3B3532\" stroke-width=\"3\" stroke-linecap=\"round\"/><ellipse cx=\"60\" cy=\"76\" rx=\"2.8\" ry=\"3.2\" fill=\"#6B3B28\"/>"
      },
      "won_over": {
        "eyes": "<path d=\"M46.5 56.3c1.5-2.6 4.5-2.6 6 0M67.5 56.3c1.5-2.6 4.5-2.6 6 0\" fill=\"none\" stroke=\"#1C1715\" stroke-width=\"1.7\" stroke-linecap=\"round\"/>",
        "rest": "<path d=\"M43 45l12-2M77 45l-12-2\" fill=\"none\" stroke=\"#3B3532\" stroke-width=\"3\" stroke-linecap=\"round\"/><path d=\"M53 73.5c4.5 6.5 9.5 6.5 14 0z\" fill=\"#6B3B28\"/>"
      },
      "pleased": {
        "eyes": "<circle cx=\"49.5\" cy=\"55.5\" r=\"1.9\" fill=\"#1C1715\"/><circle cx=\"70.5\" cy=\"55.5\" r=\"1.9\" fill=\"#1C1715\"/>",
        "rest": "<path d=\"M43 45l12-2M77 45l-12-2\" fill=\"none\" stroke=\"#3B3532\" stroke-width=\"3\" stroke-linecap=\"round\"/><path d=\"M53 74c4.5 4 9.5 4 14 0\" fill=\"none\" stroke=\"#6B3B28\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      }
    }
  },
  "rajesh": {
    "bg": "#564E49",
    "hairBack": "",
    "body": "<path d=\"M6 200v-50c0-37 22-58 54-58s54 21 54 58v50z\" fill=\"#3B4148\"/><path d=\"M50 72h20v24l-10 14-10-14z\" fill=\"#9C6A48\"/><path d=\"M49 87l11 17 11-17 7 7-7 100H49L42 94z\" fill=\"#E9E6DD\"/><path d=\"M57.5 105h5l3.5 44-6 9-6-9z\" fill=\"#8A3B3B\"/><path d=\"M42 92l-10 6 5 17 8 0 9 36 1-14zM78 92l10 6-5 17-8 0-9 36-1-14z\" fill=\"#2B3036\"/>",
    "head": "<circle cx=\"38.5\" cy=\"56\" r=\"5.2\" fill=\"#AB7651\"/><circle cx=\"81.5\" cy=\"56\" r=\"5.2\" fill=\"#AB7651\"/><path d=\"M39.5 48c0-15 8-24 20.5-24s20.5 9 20.5 24c0 9-1.5 17-5 23-4 8-9 12-15.5 12s-11.5-4-15.5-12c-3.5-6-5-14-5-23z\" fill=\"#BC8660\"/><path d=\"M38 51c-5-21 4-35 23-35 18 0 26 14 21 35-1.5-6-2.5-10-3.5-14-9-1-17-4-22-9-3 5-8 8-13 9-2.5 4-4 8-5.5 14z\" fill=\"#1F1917\"/><path d=\"M39.2 47c-.4-4 .2-8 1.8-11M81 47c.4-4-.2-8-1.8-11\" fill=\"none\" stroke=\"#8E8781\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>",
    "overFace": "",
    "expressions": {
      "listening": {
        "eyes": "<circle cx=\"51.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"68.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M45.5 47.1L55.5 46.1M74.5 47.1L64.5 46.1\" fill=\"none\" stroke=\"#1F1917\" stroke-width=\"3\" stroke-linecap=\"round\"/><path d=\"M55 70c3 1.6 7 1.6 10 0\" fill=\"none\" stroke=\"#5E3323\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "unmoved": {
        "eyes": "<circle cx=\"53.3\" cy=\"53.6\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"70.3\" cy=\"53.6\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M45.5 45.9L55.5 45.9M74.5 45.9L64.5 45.9\" fill=\"none\" stroke=\"#1F1917\" stroke-width=\"3\" stroke-linecap=\"round\"/><path d=\"M55 70h10\" fill=\"none\" stroke=\"#5E3323\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "hurt": {
        "eyes": "<circle cx=\"49.7\" cy=\"55.7\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"66.7\" cy=\"55.7\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M45.5 44.9L55.5 48.3M74.5 44.9L64.5 48.3\" fill=\"none\" stroke=\"#1F1917\" stroke-width=\"3\" stroke-linecap=\"round\"/><path d=\"M54.5 71.6c3-2.6 8-2.6 11 0\" fill=\"none\" stroke=\"#5E3323\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "surprised": {
        "eyes": "<circle cx=\"51.5\" cy=\"55\" r=\"2.6\" fill=\"#15110F\"/><circle cx=\"68.5\" cy=\"55\" r=\"2.6\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M45.5 44L55.5 42M74.5 44L64.5 42\" fill=\"none\" stroke=\"#1F1917\" stroke-width=\"3\" stroke-linecap=\"round\"/><ellipse cx=\"60\" cy=\"71\" rx=\"2.8\" ry=\"3.4\" fill=\"#5E3323\"/>"
      },
      "won_over": {
        "eyes": "<path d=\"M48.5 56c1.5-2.6 4.5-2.6 6 0M65.5 56c1.5-2.6 4.5-2.6 6 0\" fill=\"none\" stroke=\"#15110F\" stroke-width=\"1.8\" stroke-linecap=\"round\"/>",
        "rest": "<path d=\"M45.5 46.5L55.5 44.9M74.5 46.5L64.5 44.9\" fill=\"none\" stroke=\"#1F1917\" stroke-width=\"3\" stroke-linecap=\"round\"/><path d=\"M53 68c4.5 6.5 9.5 6.5 14 0z\" fill=\"#5E3323\"/>"
      },
      "pleased": {
        "eyes": "<circle cx=\"51.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"68.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M45.5 46.5L55.5 45.3M74.5 46.5L64.5 45.3\" fill=\"none\" stroke=\"#1F1917\" stroke-width=\"3\" stroke-linecap=\"round\"/><path d=\"M53 69c4.5 4 9.5 4 14 0\" fill=\"none\" stroke=\"#5E3323\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      }
    }
  },
  "woman_young": {
    "bg": "#35525A",
    "hairBack": "<circle cx=\"60\" cy=\"27\" r=\"14\" fill=\"#241714\"/><circle cx=\"46\" cy=\"31\" r=\"12\" fill=\"#241714\"/><circle cx=\"74\" cy=\"31\" r=\"12\" fill=\"#241714\"/><circle cx=\"38\" cy=\"43\" r=\"11\" fill=\"#241714\"/><circle cx=\"82\" cy=\"43\" r=\"11\" fill=\"#241714\"/><circle cx=\"35\" cy=\"57\" r=\"11\" fill=\"#241714\"/><circle cx=\"85\" cy=\"57\" r=\"11\" fill=\"#241714\"/><circle cx=\"37\" cy=\"71\" r=\"10.5\" fill=\"#241714\"/><circle cx=\"83\" cy=\"71\" r=\"10.5\" fill=\"#241714\"/><circle cx=\"43\" cy=\"82\" r=\"8.5\" fill=\"#241714\"/><circle cx=\"77\" cy=\"82\" r=\"8.5\" fill=\"#241714\"/>",
    "body": "<path d=\"M10 200v-50c0-36 20-57 50-57s50 21 50 57v50z\" fill=\"#5B7391\"/><path d=\"M47 92.5c3 9 8 13.5 13 13.5s10-4.5 13-13.5l8 2c-3 14-11 22-21 22s-18-8-21-22z\" fill=\"#EFE9DD\"/><path d=\"M51 73h18v21c0 6-4 10-9 10s-9-4-9-10z\" fill=\"#94603F\"/>",
    "head": "<path d=\"M42 51c0-14 7-23 18-23s18 9 18 23c0 17-8 31-18 31S42 68 42 51z\" fill=\"#AE7650\"/><circle cx=\"49\" cy=\"32\" r=\"6.5\" fill=\"#241714\"/><circle cx=\"58\" cy=\"29.5\" r=\"7\" fill=\"#241714\"/><circle cx=\"67\" cy=\"30.5\" r=\"6.5\" fill=\"#241714\"/><circle cx=\"74\" cy=\"36\" r=\"5.5\" fill=\"#241714\"/><circle cx=\"43.5\" cy=\"39\" r=\"5.5\" fill=\"#241714\"/>",
    "overFace": "<circle cx=\"41.5\" cy=\"69\" r=\"3\" fill=\"none\" stroke=\"#E3C27A\" stroke-width=\"1.4\"/><circle cx=\"78.5\" cy=\"69\" r=\"3\" fill=\"none\" stroke=\"#E3C27A\" stroke-width=\"1.4\"/>",
    "expressions": {
      "listening": {
        "eyes": "<circle cx=\"52.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"67.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M46.5 47.6L56.5 46.6M73.5 47.6L63.5 46.6\" fill=\"none\" stroke=\"#241714\" stroke-width=\"2\" stroke-linecap=\"round\"/><path d=\"M55 69c3 1.6 7 1.6 10 0\" fill=\"none\" stroke=\"#6E3428\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "unmoved": {
        "eyes": "<circle cx=\"54.3\" cy=\"53.6\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"69.3\" cy=\"53.6\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M46.5 46.4L56.5 46.4M73.5 46.4L63.5 46.4\" fill=\"none\" stroke=\"#241714\" stroke-width=\"2\" stroke-linecap=\"round\"/><path d=\"M55 69h10\" fill=\"none\" stroke=\"#6E3428\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "hurt": {
        "eyes": "<circle cx=\"50.7\" cy=\"55.7\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"65.7\" cy=\"55.7\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M46.5 45.4L56.5 48.8M73.5 45.4L63.5 48.8\" fill=\"none\" stroke=\"#241714\" stroke-width=\"2\" stroke-linecap=\"round\"/><path d=\"M54.5 70.6c3-2.6 8-2.6 11 0\" fill=\"none\" stroke=\"#6E3428\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "surprised": {
        "eyes": "<circle cx=\"52.5\" cy=\"55\" r=\"2.6\" fill=\"#15110F\"/><circle cx=\"67.5\" cy=\"55\" r=\"2.6\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M46.5 44.5L56.5 42.5M73.5 44.5L63.5 42.5\" fill=\"none\" stroke=\"#241714\" stroke-width=\"2\" stroke-linecap=\"round\"/><ellipse cx=\"60\" cy=\"70\" rx=\"2.8\" ry=\"3.4\" fill=\"#6E3428\"/>"
      },
      "won_over": {
        "eyes": "<path d=\"M49.5 56c1.5-2.6 4.5-2.6 6 0M64.5 56c1.5-2.6 4.5-2.6 6 0\" fill=\"none\" stroke=\"#15110F\" stroke-width=\"1.8\" stroke-linecap=\"round\"/>",
        "rest": "<path d=\"M46.5 47L56.5 45.4M73.5 47L63.5 45.4\" fill=\"none\" stroke=\"#241714\" stroke-width=\"2\" stroke-linecap=\"round\"/><path d=\"M53 67c4.5 6.5 9.5 6.5 14 0z\" fill=\"#6E3428\"/>"
      },
      "pleased": {
        "eyes": "<circle cx=\"52.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"67.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M46.5 47L56.5 45.8M73.5 47L63.5 45.8\" fill=\"none\" stroke=\"#241714\" stroke-width=\"2\" stroke-linecap=\"round\"/><path d=\"M53 68c4.5 4 9.5 4 14 0\" fill=\"none\" stroke=\"#6E3428\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      }
    }
  },
  "woman_middle": {
    "bg": "#35525A",
    "hairBack": "<path d=\"M35 60c-4-30 8-44 25-44s30 13 26 44c-1 9-1 16-4 22H38c-3-6-2-13-3-22z\" fill=\"#2A1B18\"/>",
    "body": "<path d=\"M10 200v-50c0-36 20-57 50-57s50 21 50 57v50z\" fill=\"#23262E\"/><path d=\"M47 93l13 26 13-26 4 3-13 60h-8L43 96z\" fill=\"#EFE7DA\"/><path d=\"M51 74h18v20c0 6-4 10-9 10s-9-4-9-10z\" fill=\"#AD7450\"/>",
    "head": "<path d=\"M42 50c0-14 7-23 18-23s18 9 18 23c0 17-8 31-18 31S42 67 42 50z\" fill=\"#C78C65\"/><path d=\"M39.5 60c-2-24 6-37 22-37 13 0 20 11 19 37-2-11-5-19-10-24-8 4-20 5-27 6-2 5-3 11-4 18z\" fill=\"#2A1B18\"/>",
    "overFace": "<g fill=\"none\" stroke=\"#1C1715\" stroke-width=\"1.5\"><rect x=\"45\" y=\"49.5\" width=\"13.5\" height=\"11\" rx=\"4\"/><rect x=\"61.5\" y=\"49.5\" width=\"13.5\" height=\"11\" rx=\"4\"/><path d=\"M58.5 54h3\"/></g><circle cx=\"41.5\" cy=\"67\" r=\"1.8\" fill=\"#EDE6D8\"/><circle cx=\"78.5\" cy=\"67\" r=\"1.8\" fill=\"#EDE6D8\"/>",
    "expressions": {
      "listening": {
        "eyes": "<circle cx=\"52.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"67.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M46.5 47.1L56.5 46.1M73.5 47.1L63.5 46.1\" fill=\"none\" stroke=\"#2A1B18\" stroke-width=\"2\" stroke-linecap=\"round\"/><path d=\"M55 69c3 1.6 7 1.6 10 0\" fill=\"none\" stroke=\"#8E3B38\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "unmoved": {
        "eyes": "<circle cx=\"54.3\" cy=\"53.6\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"69.3\" cy=\"53.6\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M46.5 45.9L56.5 45.9M73.5 45.9L63.5 45.9\" fill=\"none\" stroke=\"#2A1B18\" stroke-width=\"2\" stroke-linecap=\"round\"/><path d=\"M55 69h10\" fill=\"none\" stroke=\"#8E3B38\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "hurt": {
        "eyes": "<circle cx=\"50.7\" cy=\"55.7\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"65.7\" cy=\"55.7\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M46.5 44.9L56.5 48.3M73.5 44.9L63.5 48.3\" fill=\"none\" stroke=\"#2A1B18\" stroke-width=\"2\" stroke-linecap=\"round\"/><path d=\"M54.5 70.6c3-2.6 8-2.6 11 0\" fill=\"none\" stroke=\"#8E3B38\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "surprised": {
        "eyes": "<circle cx=\"52.5\" cy=\"55\" r=\"2.6\" fill=\"#15110F\"/><circle cx=\"67.5\" cy=\"55\" r=\"2.6\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M46.5 44L56.5 42M73.5 44L63.5 42\" fill=\"none\" stroke=\"#2A1B18\" stroke-width=\"2\" stroke-linecap=\"round\"/><ellipse cx=\"60\" cy=\"70\" rx=\"2.8\" ry=\"3.4\" fill=\"#8E3B38\"/>"
      },
      "won_over": {
        "eyes": "<path d=\"M49.5 56c1.5-2.6 4.5-2.6 6 0M64.5 56c1.5-2.6 4.5-2.6 6 0\" fill=\"none\" stroke=\"#15110F\" stroke-width=\"1.8\" stroke-linecap=\"round\"/>",
        "rest": "<path d=\"M46.5 46.5L56.5 44.9M73.5 46.5L63.5 44.9\" fill=\"none\" stroke=\"#2A1B18\" stroke-width=\"2\" stroke-linecap=\"round\"/><path d=\"M53 67c4.5 6.5 9.5 6.5 14 0z\" fill=\"#8E3B38\"/>"
      },
      "pleased": {
        "eyes": "<circle cx=\"52.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"67.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M46.5 46.5L56.5 45.3M73.5 46.5L63.5 45.3\" fill=\"none\" stroke=\"#2A1B18\" stroke-width=\"2\" stroke-linecap=\"round\"/><path d=\"M53 68c4.5 4 9.5 4 14 0\" fill=\"none\" stroke=\"#8E3B38\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      }
    }
  },
  "woman_older": {
    "bg": "#35525A",
    "hairBack": "",
    "body": "<path d=\"M10 200v-50c0-36 20-57 50-57s50 21 50 57v50z\" fill=\"#8C3F4C\"/><path d=\"M76 95c14 6 28 22 32 50v55H70c-6-40-14-70-34-100l10-6c8 12 20 14 30 1z\" fill=\"#C98A3C\"/><path d=\"M51 73h18v21c0 6-4 10-9 10s-9-4-9-10z\" fill=\"#A66E4A\"/>",
    "head": "<circle cx=\"60\" cy=\"17\" r=\"9\" fill=\"#4A423D\"/><path d=\"M39 58c-4-28 6-41 21-41s25 13 21 41c-1 6-3 11-6 14H45c-3-3-5-8-6-14z\" fill=\"#4A423D\"/><path d=\"M42 51c0-14 7-23 18-23s18 9 18 23c0 17-8 31-18 31S42 68 42 51z\" fill=\"#C0865F\"/><path d=\"M40.5 57c-1-19 7-31 19.5-31s20.5 12 19.5 31c-2-9-8-16-19.5-22-11.5 6-17.5 13-19.5 22z\" fill=\"#4A423D\"/><path d=\"M53 30c-5 3-8 7-10 12M67 30c5 3 8 7 10 12\" fill=\"none\" stroke=\"#9A938C\" stroke-width=\"1.8\" stroke-linecap=\"round\"/><circle cx=\"60\" cy=\"42.5\" r=\"1.9\" fill=\"#8C2430\"/>",
    "overFace": "<circle cx=\"41.5\" cy=\"66\" r=\"2.1\" fill=\"#F0C672\"/><circle cx=\"78.5\" cy=\"66\" r=\"2.1\" fill=\"#F0C672\"/>",
    "expressions": {
      "listening": {
        "eyes": "<circle cx=\"52.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"67.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M46.5 47.6L56.5 46.6M73.5 47.6L63.5 46.6\" fill=\"none\" stroke=\"#3A322E\" stroke-width=\"2\" stroke-linecap=\"round\"/><path d=\"M55 69c3 1.6 7 1.6 10 0\" fill=\"none\" stroke=\"#70402B\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "unmoved": {
        "eyes": "<circle cx=\"54.3\" cy=\"53.6\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"69.3\" cy=\"53.6\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M46.5 46.4L56.5 46.4M73.5 46.4L63.5 46.4\" fill=\"none\" stroke=\"#3A322E\" stroke-width=\"2\" stroke-linecap=\"round\"/><path d=\"M55 69h10\" fill=\"none\" stroke=\"#70402B\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "hurt": {
        "eyes": "<circle cx=\"50.7\" cy=\"55.7\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"65.7\" cy=\"55.7\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M46.5 45.4L56.5 48.8M73.5 45.4L63.5 48.8\" fill=\"none\" stroke=\"#3A322E\" stroke-width=\"2\" stroke-linecap=\"round\"/><path d=\"M54.5 70.6c3-2.6 8-2.6 11 0\" fill=\"none\" stroke=\"#70402B\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "surprised": {
        "eyes": "<circle cx=\"52.5\" cy=\"55\" r=\"2.6\" fill=\"#15110F\"/><circle cx=\"67.5\" cy=\"55\" r=\"2.6\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M46.5 44.5L56.5 42.5M73.5 44.5L63.5 42.5\" fill=\"none\" stroke=\"#3A322E\" stroke-width=\"2\" stroke-linecap=\"round\"/><ellipse cx=\"60\" cy=\"70\" rx=\"2.8\" ry=\"3.4\" fill=\"#70402B\"/>"
      },
      "won_over": {
        "eyes": "<path d=\"M49.5 56c1.5-2.6 4.5-2.6 6 0M64.5 56c1.5-2.6 4.5-2.6 6 0\" fill=\"none\" stroke=\"#15110F\" stroke-width=\"1.8\" stroke-linecap=\"round\"/>",
        "rest": "<path d=\"M46.5 47L56.5 45.4M73.5 47L63.5 45.4\" fill=\"none\" stroke=\"#3A322E\" stroke-width=\"2\" stroke-linecap=\"round\"/><path d=\"M53 67c4.5 6.5 9.5 6.5 14 0z\" fill=\"#70402B\"/>"
      },
      "pleased": {
        "eyes": "<circle cx=\"52.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"67.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M46.5 47L56.5 45.8M73.5 47L63.5 45.8\" fill=\"none\" stroke=\"#3A322E\" stroke-width=\"2\" stroke-linecap=\"round\"/><path d=\"M53 68c4.5 4 9.5 4 14 0\" fill=\"none\" stroke=\"#70402B\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      }
    }
  },
  "man_young": {
    "bg": "#35525A",
    "hairBack": "",
    "body": "<path d=\"M8 200v-50c0-37 21-57 52-57s52 20 52 57v50z\" fill=\"#8C7A9C\"/><path d=\"M42 94c2 14 9 22 18 22s16-8 18-22l7 4c-2 18-12 29-25 29S37 116 35 98z\" fill=\"#75648A\"/><path d=\"M50 72h20v22c0 7-4 12-10 12s-10-5-10-12z\" fill=\"#A8724C\"/><path d=\"M52 112v20M68 112v20\" fill=\"none\" stroke=\"#E9E2D4\" stroke-width=\"1.8\" stroke-linecap=\"round\"/>",
    "head": "<circle cx=\"39\" cy=\"57\" r=\"5\" fill=\"#BE8459\"/><circle cx=\"81\" cy=\"57\" r=\"5\" fill=\"#BE8459\"/><path d=\"M40 50c0-15 8-24 20-24s20 9 20 24c0 19-8 33-20 33S40 69 40 50z\" fill=\"#D09A6E\"/><path d=\"M39.5 50c-3-12-2-20 3-25 2-6 10-10 19-9 8-2 16 2 18 9 4 5 4 14 1 25-1-6-2-10-4-13-5 1-11 0-15-3-5 3-11 4-17 3-3 3-4 7-5 13z\" fill=\"#1E1614\"/>",
    "overFace": "",
    "expressions": {
      "listening": {
        "eyes": "<circle cx=\"51.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"68.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M45.5 47.1L55.5 46.1M74.5 47.1L64.5 46.1\" fill=\"none\" stroke=\"#1E1614\" stroke-width=\"2.6\" stroke-linecap=\"round\"/><path d=\"M55 70c3 1.6 7 1.6 10 0\" fill=\"none\" stroke=\"#7A3E2C\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "unmoved": {
        "eyes": "<circle cx=\"53.3\" cy=\"53.6\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"70.3\" cy=\"53.6\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M45.5 45.9L55.5 45.9M74.5 45.9L64.5 45.9\" fill=\"none\" stroke=\"#1E1614\" stroke-width=\"2.6\" stroke-linecap=\"round\"/><path d=\"M55 70h10\" fill=\"none\" stroke=\"#7A3E2C\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "hurt": {
        "eyes": "<circle cx=\"49.7\" cy=\"55.7\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"66.7\" cy=\"55.7\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M45.5 44.9L55.5 48.3M74.5 44.9L64.5 48.3\" fill=\"none\" stroke=\"#1E1614\" stroke-width=\"2.6\" stroke-linecap=\"round\"/><path d=\"M54.5 71.6c3-2.6 8-2.6 11 0\" fill=\"none\" stroke=\"#7A3E2C\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "surprised": {
        "eyes": "<circle cx=\"51.5\" cy=\"55\" r=\"2.6\" fill=\"#15110F\"/><circle cx=\"68.5\" cy=\"55\" r=\"2.6\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M45.5 44L55.5 42M74.5 44L64.5 42\" fill=\"none\" stroke=\"#1E1614\" stroke-width=\"2.6\" stroke-linecap=\"round\"/><ellipse cx=\"60\" cy=\"71\" rx=\"2.8\" ry=\"3.4\" fill=\"#7A3E2C\"/>"
      },
      "won_over": {
        "eyes": "<path d=\"M48.5 56c1.5-2.6 4.5-2.6 6 0M65.5 56c1.5-2.6 4.5-2.6 6 0\" fill=\"none\" stroke=\"#15110F\" stroke-width=\"1.8\" stroke-linecap=\"round\"/>",
        "rest": "<path d=\"M45.5 46.5L55.5 44.9M74.5 46.5L64.5 44.9\" fill=\"none\" stroke=\"#1E1614\" stroke-width=\"2.6\" stroke-linecap=\"round\"/><path d=\"M53 68c4.5 6.5 9.5 6.5 14 0z\" fill=\"#7A3E2C\"/>"
      },
      "pleased": {
        "eyes": "<circle cx=\"51.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"68.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M45.5 46.5L55.5 45.3M74.5 46.5L64.5 45.3\" fill=\"none\" stroke=\"#1E1614\" stroke-width=\"2.6\" stroke-linecap=\"round\"/><path d=\"M53 69c4.5 4 9.5 4 14 0\" fill=\"none\" stroke=\"#7A3E2C\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      }
    }
  },
  "man_middle": {
    "bg": "#35525A",
    "hairBack": "",
    "body": "<path d=\"M6 200v-50c0-37 22-58 54-58s54 21 54 58v50z\" fill=\"#6E7F6A\"/><path d=\"M50 72h20v22l-10 12-10-12z\" fill=\"#80522F\"/><path d=\"M46 90l14 16 14-16 7 6-10 18-11-8-11 8-10-18z\" fill=\"#82947D\"/>",
    "head": "<circle cx=\"38\" cy=\"56\" r=\"5.3\" fill=\"#8C5D3B\"/><circle cx=\"82\" cy=\"56\" r=\"5.3\" fill=\"#8C5D3B\"/><path d=\"M39 49c0-15 8-25 21-25s21 10 21 25c0 20-9 35-21 35S39 69 39 49z\" fill=\"#9E6C47\"/><path d=\"M39 58c2 3 4 6 6 7 4-2 9-3.5 15-3.5s11 1.5 15 3.5c2-1 4-4 6-7 0 18-9 29-21 29S39 76 39 58z\" fill=\"#2C211D\"/><path d=\"M53 67.5c2-1.6 12-1.6 14 0 1 4-2 7.5-7 7.5s-8-3.5-7-7.5z\" fill=\"#9E6C47\"/><path d=\"M38.5 52c-4-18 3-32 21.5-32s25.5 14 21.5 32c-1.5-7-3-12-5.5-16-9-4-23-4-32 0-2.5 4-4 9-5.5 16z\" fill=\"#2C211D\"/>",
    "overFace": "",
    "expressions": {
      "listening": {
        "eyes": "<circle cx=\"51.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"68.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M45.5 47.1L55.5 46.1M74.5 47.1L64.5 46.1\" fill=\"none\" stroke=\"#2C211D\" stroke-width=\"3\" stroke-linecap=\"round\"/><path d=\"M55 70c3 1.6 7 1.6 10 0\" fill=\"none\" stroke=\"#4A241A\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "unmoved": {
        "eyes": "<circle cx=\"53.3\" cy=\"53.6\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"70.3\" cy=\"53.6\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M45.5 45.9L55.5 45.9M74.5 45.9L64.5 45.9\" fill=\"none\" stroke=\"#2C211D\" stroke-width=\"3\" stroke-linecap=\"round\"/><path d=\"M55 70h10\" fill=\"none\" stroke=\"#4A241A\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "hurt": {
        "eyes": "<circle cx=\"49.7\" cy=\"55.7\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"66.7\" cy=\"55.7\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M45.5 44.9L55.5 48.3M74.5 44.9L64.5 48.3\" fill=\"none\" stroke=\"#2C211D\" stroke-width=\"3\" stroke-linecap=\"round\"/><path d=\"M54.5 71.6c3-2.6 8-2.6 11 0\" fill=\"none\" stroke=\"#4A241A\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "surprised": {
        "eyes": "<circle cx=\"51.5\" cy=\"55\" r=\"2.6\" fill=\"#15110F\"/><circle cx=\"68.5\" cy=\"55\" r=\"2.6\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M45.5 44L55.5 42M74.5 44L64.5 42\" fill=\"none\" stroke=\"#2C211D\" stroke-width=\"3\" stroke-linecap=\"round\"/><ellipse cx=\"60\" cy=\"71\" rx=\"2.8\" ry=\"3.4\" fill=\"#4A241A\"/>"
      },
      "won_over": {
        "eyes": "<path d=\"M48.5 56c1.5-2.6 4.5-2.6 6 0M65.5 56c1.5-2.6 4.5-2.6 6 0\" fill=\"none\" stroke=\"#15110F\" stroke-width=\"1.8\" stroke-linecap=\"round\"/>",
        "rest": "<path d=\"M45.5 46.5L55.5 44.9M74.5 46.5L64.5 44.9\" fill=\"none\" stroke=\"#2C211D\" stroke-width=\"3\" stroke-linecap=\"round\"/><path d=\"M53 68c4.5 6.5 9.5 6.5 14 0z\" fill=\"#4A241A\"/>"
      },
      "pleased": {
        "eyes": "<circle cx=\"51.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"68.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M45.5 46.5L55.5 45.3M74.5 46.5L64.5 45.3\" fill=\"none\" stroke=\"#2C211D\" stroke-width=\"3\" stroke-linecap=\"round\"/><path d=\"M53 69c4.5 4 9.5 4 14 0\" fill=\"none\" stroke=\"#4A241A\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      }
    }
  },
  "man_older": {
    "bg": "#35525A",
    "hairBack": "",
    "body": "<path d=\"M8 200v-50c0-37 22-57 52-57s52 20 52 57v50z\" fill=\"#C9C3B4\"/><path d=\"M26 200V104c7-5 15-8 22-10l12 34 12-34c7 2 15 5 22 10v96z\" fill=\"#566044\"/><path d=\"M50 72h20v24c0 7-5 11-10 13-5-2-10-6-10-13z\" fill=\"#7E5236\"/><path d=\"M48 91l12 17 12-17 7 5-7 18-12-8-12 8-7-18z\" fill=\"#DDD8CA\"/>",
    "head": "<circle cx=\"37.5\" cy=\"57\" r=\"5.4\" fill=\"#8A5B3C\"/><circle cx=\"82.5\" cy=\"57\" r=\"5.4\" fill=\"#8A5B3C\"/><path d=\"M38.5 50c0-16 9-26 21.5-26s21.5 10 21.5 26c0 19-9 33-21.5 33S38.5 69 38.5 50z\" fill=\"#9A6846\"/><path d=\"M37 54c-5-22 5-37 24-37 18 0 27 14 22 37-1-6-3-11-5-15-10-1-26-2-35-1-3 5-5 10-6 16z\" fill=\"#A9A39B\"/><path d=\"M52 66.5c4-2.5 12-2.5 16 0\" fill=\"none\" stroke=\"#A9A39B\" stroke-width=\"4\" stroke-linecap=\"round\"/>",
    "overFace": "<g fill=\"none\" stroke=\"#2A2523\" stroke-width=\"1.6\"><circle cx=\"51.5\" cy=\"55\" r=\"7\"/><circle cx=\"68.5\" cy=\"55\" r=\"7\"/><path d=\"M58.5 54.5h3\"/></g>",
    "expressions": {
      "listening": {
        "eyes": "<circle cx=\"51.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"68.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M45.5 47.1L55.5 46.1M74.5 47.1L64.5 46.1\" fill=\"none\" stroke=\"#8B857D\" stroke-width=\"2.6\" stroke-linecap=\"round\"/><path d=\"M55 74c3 1.6 7 1.6 10 0\" fill=\"none\" stroke=\"#4E2A1C\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "unmoved": {
        "eyes": "<circle cx=\"53.3\" cy=\"53.6\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"70.3\" cy=\"53.6\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M45.5 45.9L55.5 45.9M74.5 45.9L64.5 45.9\" fill=\"none\" stroke=\"#8B857D\" stroke-width=\"2.6\" stroke-linecap=\"round\"/><path d=\"M55 74h10\" fill=\"none\" stroke=\"#4E2A1C\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "hurt": {
        "eyes": "<circle cx=\"49.7\" cy=\"55.7\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"66.7\" cy=\"55.7\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M45.5 44.9L55.5 48.3M74.5 44.9L64.5 48.3\" fill=\"none\" stroke=\"#8B857D\" stroke-width=\"2.6\" stroke-linecap=\"round\"/><path d=\"M54.5 75.6c3-2.6 8-2.6 11 0\" fill=\"none\" stroke=\"#4E2A1C\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      },
      "surprised": {
        "eyes": "<circle cx=\"51.5\" cy=\"55\" r=\"2.6\" fill=\"#15110F\"/><circle cx=\"68.5\" cy=\"55\" r=\"2.6\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M45.5 44L55.5 42M74.5 44L64.5 42\" fill=\"none\" stroke=\"#8B857D\" stroke-width=\"2.6\" stroke-linecap=\"round\"/><ellipse cx=\"60\" cy=\"75\" rx=\"2.8\" ry=\"3.4\" fill=\"#4E2A1C\"/>"
      },
      "won_over": {
        "eyes": "<path d=\"M48.5 56c1.5-2.6 4.5-2.6 6 0M65.5 56c1.5-2.6 4.5-2.6 6 0\" fill=\"none\" stroke=\"#15110F\" stroke-width=\"1.8\" stroke-linecap=\"round\"/>",
        "rest": "<path d=\"M45.5 46.5L55.5 44.9M74.5 46.5L64.5 44.9\" fill=\"none\" stroke=\"#8B857D\" stroke-width=\"2.6\" stroke-linecap=\"round\"/><path d=\"M53 72c4.5 6.5 9.5 6.5 14 0z\" fill=\"#4E2A1C\"/>"
      },
      "pleased": {
        "eyes": "<circle cx=\"51.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"68.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/>",
        "rest": "<path d=\"M45.5 46.5L55.5 45.3M74.5 46.5L64.5 45.3\" fill=\"none\" stroke=\"#8B857D\" stroke-width=\"2.6\" stroke-linecap=\"round\"/><path d=\"M53 73c4.5 4 9.5 4 14 0\" fill=\"none\" stroke=\"#4E2A1C\" stroke-width=\"2.2\" stroke-linecap=\"round\"/>"
      }
    }
  }
};

export const PLAYER_FACES: Record<"woman" | "man", { bg: string; art: string }> = {
  "woman": {
    "bg": "#2B4166",
    "art": "<path d=\"M32 58c-4-28 9-43 29-43 21 0 32 15 29 43-1 14 1 28 6 44 2 8-2 12-8 12H33c-7 0-10-5-8-12 5-16 8-30 7-44z\" fill=\"#241713\"/><path d=\"M10 150c0-36 20-57 50-57s50 21 50 57z\" fill=\"#D29A45\"/><rect x=\"10\" y=\"149\" width=\"100\" height=\"40\" fill=\"#D29A45\"/><path d=\"M51 74h18v21c0 5-4 10-9 10s-9-5-9-10z\" fill=\"#A66E4A\"/><path d=\"M42 51c0-14 7-23 18-23s18 9 18 23c0 17-8 30-18 30S42 68 42 51z\" fill=\"#BE845C\"/><path d=\"M44 47.5c2.5-1.8 6-1.8 8.5-.5M76 47.5c-2.5-1.8-6-1.8-8.5-.5\" fill=\"none\" stroke=\"#241713\" stroke-width=\"2\" stroke-linecap=\"round\" transform=\"translate(0 3)\"/><path d=\"M40 60c-1-24 6-35 21-35 13 0 21 10 19 35-3-12-8-21-16-28-5 11-14 20-24 28z\" fill=\"#241713\"/><circle cx=\"52.5\" cy=\"56\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"67.5\" cy=\"56\" r=\"1.9\" fill=\"#15110F\"/><path d=\"M53 67c4.5 4.5 9.5 4.5 14 0\" fill=\"none\" stroke=\"#70402B\" stroke-width=\"2.2\" stroke-linecap=\"round\"/><circle cx=\"41.5\" cy=\"66\" r=\"2.2\" fill=\"#F0D9A0\"/><circle cx=\"78.5\" cy=\"66\" r=\"2.2\" fill=\"#F0D9A0\"/><path d=\"M47 96l13 24 13-24\" fill=\"none\" stroke=\"#9C6A22\" stroke-width=\"3\"/><path d=\"M60 120v60\" stroke=\"#9C6A22\" stroke-width=\"2.5\"/>"
  },
  "man": {
    "bg": "#4A3A66",
    "art": "<path d=\"M6 150c0-37 22-58 54-58s54 21 54 58z\" fill=\"#7FA3B5\"/><rect x=\"6\" y=\"149\" width=\"108\" height=\"40\" fill=\"#7FA3B5\"/><path d=\"M44 93l16 20 16-20 6 3-13 94H51l-13-94z\" fill=\"#F1ECE2\"/><path d=\"M50 74h20v21c0 6-5 10-10 10s-10-4-10-10z\" fill=\"#8F5E3E\"/><circle cx=\"38\" cy=\"56\" r=\"5.5\" fill=\"#9C6846\"/><circle cx=\"82\" cy=\"56\" r=\"5.5\" fill=\"#9C6846\"/><path d=\"M39 50c0-15 8-24 21-24s21 9 21 24c0 19-9 32-21 32S39 69 39 50z\" fill=\"#A9734E\"/><path d=\"M39.5 58c1 14 8 24 20.5 24s19.5-10 20.5-24c-2 6-5 9-9 9-3-2.5-7-3-11.5-3s-8.5.5-11.5 3c-4 0-7-3-9-9z\" fill=\"#2A1D18\" opacity=\".42\"/><path d=\"M37 53c-4-18 3-33 19-35 14-5 29 4 27 35-2-5-4-9-5-14-8 1-22 0-31-6-4 5-8 12-10 20z\" fill=\"#1A1210\"/><path d=\"M45 48.5c3-1.8 7-1.8 10 0M75 48.5c-3-1.8-7-1.8-10 0\" fill=\"none\" stroke=\"#1A1210\" stroke-width=\"2.8\" stroke-linecap=\"round\"/><circle cx=\"51.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/><circle cx=\"68.5\" cy=\"55\" r=\"1.9\" fill=\"#15110F\"/><path d=\"M53.5 71c4 3 9 3 13 0\" fill=\"none\" stroke=\"#4A291B\" stroke-width=\"2.2\" stroke-linecap=\"round\"/><path d=\"M44 93l-6 3 8 22 14-5zM76 93l6 3-8 22-14-5z\" fill=\"#A5C3D1\"/>"
  }
};

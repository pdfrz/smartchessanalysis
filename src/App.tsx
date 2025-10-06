import {
  ActionIcon,
  Autocomplete,
  Input,
  MantineProvider,
  TextInput,
  Textarea,
  localStorageColorSchemeManager,
} from "@mantine/core";
import { Notifications } from "@mantine/notifications";
import { RouterProvider, createRouter } from "@tanstack/react-router";
// Import environment detection
import { getDefaultStore, useAtom, useAtomValue } from "jotai";
import { ContextMenuProvider } from "mantine-contextmenu";
import { useEffect } from "react";
import { Helmet } from "react-helmet";
import {
  activeTabAtom,
  fontSizeAtom,
  nativeBarAtom,
  pieceSetAtom,
  primaryColorAtom,
  spellCheckAtom,
  storedDocumentDirAtom,
  tabsAtom,
} from "./state/atoms";

import "@/styles/chessgroundBaseOverride.css";
import "@/styles/chessgroundColorsOverride.css";

import "@mantine/charts/styles.css";
import "@mantine/core/styles.css";
import "@mantine/dates/styles.css";
import "@mantine/notifications/styles.css";
import "@mantine/tiptap/styles.css";

import "mantine-contextmenu/styles.css";
import "mantine-datatable/styles.css";

import "@/styles/global.css";

import { openFile } from "./utils/files";
import { isTauri, isBrowser } from "./utils/environment";

const colorSchemeManager = localStorageColorSchemeManager({
  key: "mantine-color-scheme",
});

import ErrorComponent from "@/components/ErrorComponent";
import { routeTree } from "./routeTree.gen";

export type Dirs = {
  documentDir: string;
};

const router = createRouter({
  routeTree,
  defaultErrorComponent: ErrorComponent,
  context: {
    loadDirs: async () => {
      const store = getDefaultStore();
      let doc = store.get(storedDocumentDirAtom);
      
      if (!doc) {
        if (isTauri) {
          try {
            const { resolve, documentDir } = await import("@tauri-apps/api/path");
            doc = await resolve(await documentDir(), "EnCroissant");
          } catch (error) {
            console.warn("Failed to get document directory:", error);
            doc = "/documents/EnCroissant";
          }
        } else {
          // Browser fallback
          doc = "/browser/documents/EnCroissant";
        }
      }
      
      const dirs: Dirs = { documentDir: doc };
      return dirs;
    },
  },
});

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}

export default function App() {
  const primaryColor = useAtomValue(primaryColorAtom);
  const pieceSet = useAtomValue(pieceSetAtom);
  const [, setTabs] = useAtom(tabsAtom);
  const [, setActiveTab] = useAtom(activeTabAtom);

  useEffect(() => {
    (async () => {
      try {
        if (isTauri) {
          // Only run Tauri-specific code in desktop environment
          const { commands } = await import("./bindings");
          const { attachConsole, info } = await import("@tauri-apps/plugin-log");
          const { getMatches } = await import("@tauri-apps/plugin-cli");
          
          const result = await commands.closeSplashscreen();
          if (result.status === "error") {
            console.warn("Failed to close splashscreen:", result.error);
          }
          
          const detach = await attachConsole();
          info("React app started successfully");

          const matches = await getMatches();
          if (matches.args.file.occurrences > 0) {
            info(`Opening file from command line: ${matches.args.file.value}`);
            if (typeof matches.args.file.value === "string") {
              const file = matches.args.file.value;
              openFile(file, setTabs, setActiveTab);
            }
          }

          return () => {
            detach();
          };
        } else {
          // Browser environment - just log and continue
          console.log("En Croissant started in browser mode");
        }
      } catch (error) {
        console.warn("Tauri initialization failed, running in browser mode:", error);
      }
    })();
  }, [setTabs, setActiveTab]);

  const fontSize = useAtomValue(fontSizeAtom);
  const spellCheck = useAtomValue(spellCheckAtom);

  useEffect(() => {
    document.documentElement.style.fontSize = `${fontSize}%`;
  }, [fontSize]);

  return (
    <>
      <Helmet>
        <link rel="stylesheet" href={`/pieces/${pieceSet}.css`} />
      </Helmet>
      <MantineProvider
        colorSchemeManager={colorSchemeManager}
        defaultColorScheme="dark"
        theme={{
          primaryColor,
          components: {
            ActionIcon: ActionIcon.extend({
              defaultProps: {
                variant: "transparent",
                color: "gray",
              },
            }),
            TextInput: TextInput.extend({
              defaultProps: {
                spellCheck: spellCheck,
              },
            }),
            Autocomplete: Autocomplete.extend({
              defaultProps: {
                spellCheck: spellCheck,
              },
            }),
            Textarea: Textarea.extend({
              defaultProps: {
                spellCheck: spellCheck,
              },
            }),
            Input: Input.extend({
              defaultProps: {
                // @ts-ignore
                spellCheck: spellCheck,
              },
            }),
          },
          colors: {
            dark: [
              "#C1C2C5",
              "#A6A7AB",
              "#909296",
              "#5c5f66",
              "#373A40",
              "#2C2E33",
              "#25262b",
              "#1A1B1E",
              "#141517",
              "#101113",
            ],
          },
        }}
      >
        <ContextMenuProvider>
          <Notifications />
          <RouterProvider router={router} />
        </ContextMenuProvider>
      </MantineProvider>
    </>
  );
}

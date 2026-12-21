const MENU_ID = "study-hub-send-selection";

chrome.runtime.onInstalled.addListener(() => {
  chrome.sidePanel
    .setPanelBehavior({ openPanelOnActionClick: true })
    .catch(() => {});
  chrome.contextMenus.create({
    id: MENU_ID,
    title: "send selection to study hub flashcard",
    contexts: ["selection"],
  });
});

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  if (info.menuItemId !== MENU_ID || !tab?.id) return;
  const text = (info.selectionText || "").trim();
  if (text) {
    await chrome.storage.local.set({
      pendingSelection: {
        text: text.slice(0, 1800),
        pageTitle: tab.title || "",
        pageUrl: tab.url || "",
        capturedAt: Date.now(),
      },
    });
  }
  try {
    await chrome.sidePanel.open({ tabId: tab.id });
  } catch {
    // older chrome builds may ignore programmatic open
  }
});

import { describe, expect, it } from "vitest";

import { renderSegment } from "../../src/aulastep/player/assets/directives.js";

class ElementStub {
  constructor(tagName) {
    this.tagName = tagName;
    this.children = [];
    this.dataset = {};
    this.classList = { toggle() {} };
  }

  append(...children) {
    for (const child of children) this.children.push(child === null ? "null" : child);
  }

  setAttribute() {}
  querySelector() { return new ElementStub("span"); }
  addEventListener() {}
}

function withDocument(run) {
  const previousDocument = globalThis.document;
  globalThis.document = { createElement: (tagName) => new ElementStub(tagName) };
  try {
    return run();
  } finally {
    globalThis.document = previousDocument;
  }
}

function renderTextQuestion(questionType) {
  return renderSegment(
    { type: "question", id: "ssh-advantages", required: false, questionType },
    { store: { getAnswer: () => new Promise(() => {}) }, debounced: (fn) => fn, onProgress() {} }
  );
}

describe("renderSegment", () => {
  it.each(["short-text", "numeric"])("does not append a null node below %s questions", (questionType) => {
    withDocument(() => {
      const card = renderTextQuestion(questionType);

      expect(card.children).not.toContain("null");
      expect(card.children).toHaveLength(2);
      expect(card.children[1].tagName).toBe("input");
    });
  });

  it("keeps the character hint below long-text questions", () => {
    withDocument(() => {
      const card = renderTextQuestion("long-text");

      expect(card.children).toHaveLength(3);
      expect(card.children[1].tagName).toBe("textarea");
      expect(card.children[2].tagName).toBe("p");
    });
  });
});

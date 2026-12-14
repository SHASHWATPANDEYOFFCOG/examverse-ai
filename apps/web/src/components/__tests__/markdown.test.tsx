import { render } from "@testing-library/react";

import { Markdown } from "@/components/markdown";

describe("Markdown", () => {
  it("renders headings, lists and bold", () => {
    const { container } = render(<Markdown source={"# Title\n\nSome **bold** text.\n\n- one\n- two"} />);
    expect(container.querySelector("h2")).toHaveTextContent("Title");
    expect(container.querySelector("strong")).toHaveTextContent("bold");
    expect(container.querySelectorAll("li")).toHaveLength(2);
  });

  it("never interprets HTML or links from the source", () => {
    const { container } = render(
      <Markdown source={'<script>alert(1)</script>\n\n<img src=x onerror="alert(1)">\n\n[x](javascript:alert(1))'} />,
    );
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("a")).toBeNull();
    expect(container).toHaveTextContent("<script>alert(1)</script>");
  });
});

import { render } from "@testing-library/react";

import { InlineText, RichText } from "@/components/question/rich-text";

describe("RichText", () => {
  it("renders inline and display math as MathML", () => {
    const { container } = render(<RichText source={"Find $x^2$ when\n\n$$\\frac{a}{b}$$"} />);
    const maths = container.querySelectorAll("math");
    expect(maths).toHaveLength(2);
    expect(maths[1]?.getAttribute("display")).toBe("block"); // jest-dom matchers reject MathML elements
    expect(container.querySelector(".katex-html")).toBeNull(); // MathML only, no HTML layer to style
  });

  it("refuses KaTeX commands that could carry links or HTML", () => {
    const { container } = render(
      <RichText
        source={"$\\href{javascript:alert(1)}{x}$ and $\\htmlData{foo=bar}{y}$ and $\\includegraphics{a.png}$"}
      />,
    );
    expect(container.querySelector("a")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("[data-foo]")).toBeNull();
    expect(container.querySelector("[href]")).toBeNull();
  });

  it("shows a formula KaTeX cannot parse as its labelled source", () => {
    const { container } = render(<RichText source={"Broken $\\frac{a$ formula"} />);
    const code = container.querySelector("code[title='This formula could not be displayed']");
    expect(code).toHaveTextContent("$\\frac{a$");
  });

  it("stops runaway macro expansion", () => {
    const bomb = "$\\def\\a{\\a\\a}\\a$";
    const { container } = render(<RichText source={bomb} />);
    expect(container).toHaveTextContent(bomb);
  });

  it("never interprets HTML, links or images", () => {
    const { container } = render(
      <RichText
        source={'<script>alert(1)</script> <img src=x onerror="alert(1)"> [x](javascript:alert(1)) ![i](x.png)'}
      />,
    );
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("a")).toBeNull();
    expect(container).toHaveTextContent("<script>alert(1)</script>");
  });

  it("keeps line breaks, lists, marks, code and literal dollars", () => {
    const { container } = render(
      <RichText
        source={
          "Statement I: **true**\nStatement II: *false*\n\n- one\n- two\n\n1. first\n2. second\n\nCosts \\$5, use `len(x)`\n\n```python\nprint(1)\n\nprint(2)\n```"
        }
      />,
    );
    expect(container.querySelector("p br")).not.toBeNull();
    expect(container.querySelector("strong")).toHaveTextContent("true");
    expect(container.querySelector("em")).toHaveTextContent("false");
    expect(container.querySelectorAll("ul li")).toHaveLength(2);
    expect(container.querySelectorAll("ol li")).toHaveLength(2);
    expect(container).toHaveTextContent("Costs $5");
    expect(container.querySelector("p code")).toHaveTextContent("len(x)");
    const pre = container.querySelector("pre code");
    expect(pre).toHaveAttribute("data-language", "python");
    expect(pre?.textContent).toBe("print(1)\n\nprint(2)");
  });

  it("marks Hindi text with lang=hi", () => {
    const { container } = render(<InlineText source="नीचे दिए गए विकल्पों में से" lang="hi" />);
    expect(container.querySelector("[lang='hi']")).toHaveTextContent("नीचे दिए गए विकल्पों में से");
  });
});

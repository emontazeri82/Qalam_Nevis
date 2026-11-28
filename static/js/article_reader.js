
(() => {

    "use strict";

    const reader = document.getElementById("qn-reader");

    if (!reader) return;

    const source = document.getElementById("qn-source");
    const page = document.getElementById("qn-page");
    const readingArea = document.getElementById("qn-reading-area");

    const toolbar = document.getElementById("qn-toolbar");
    const pagination = document.getElementById("qn-pagination");
    const previous = document.getElementById("qn-previous");
    const next = document.getElementById("qn-next");
    const pageNumber = document.getElementById("qn-page-number");

    const progress = document.getElementById("qn-progress");
    const progressFill = document.getElementById("qn-progress-fill");

    const modeButton = document.getElementById("qn-mode");
    const ending = document.getElementById("qn-ending");

    const smaller = document.getElementById("qn-font-smaller");
    const larger = document.getElementById("qn-font-larger");
    const reset = document.getElementById("qn-font-reset");

    const interfaceIsFarsi =
        reader.dataset.interfaceLanguage === "fa";

    const articleIsFarsi =
        reader.dataset.articleLanguage === "fa";

    const labels = {

        continuous: interfaceIsFarsi
            ? "مطالعه پیوسته"
            : "Continuous reading",

        paginated: interfaceIsFarsi
            ? "مطالعه صفحه‌ای"
            : "Page reading"

    };

    const numberFormatter = new Intl.NumberFormat(
        interfaceIsFarsi ? "fa-IR" : "en"
    );

    let pages = [];
    let currentPage = 0;
    let continuousMode = false;
    let fontSize = null;
    let resizeTimer = null;


    /* ======================================
       Featured image viewer
       ====================================== */

    const imageDialog =
        document.getElementById("qn-image-dialog");

    const openImage =
        document.getElementById("qn-open-image");

    const closeImage =
        document.getElementById("qn-close-image");

    const enlargedImage =
        document.getElementById("qn-enlarged-image");

    if (imageDialog && openImage && closeImage && enlargedImage) {

        openImage.addEventListener("click", () => {

            if (!enlargedImage.getAttribute("src")) {
                enlargedImage.src = enlargedImage.dataset.src;
            }

            imageDialog.showModal();

        });

        closeImage.addEventListener("click", () => {

            imageDialog.close();

        });

        imageDialog.addEventListener("click", event => {

            if (event.target === imageDialog) {
                imageDialog.close();
            }

        });

    }


    /* ======================================
       Reader font size
       ====================================== */

    function getDefaultFontSize() {

        return window.matchMedia("(max-width: 640px)").matches
            ? 16
            : 17;

    }

    function getFontSize() {

        return fontSize ?? getDefaultFontSize();

    }

    function updateFontSize(size) {

        fontSize = Math.max(15, Math.min(24, size));

        reader.style.setProperty(
            "--qn-font-size",
            `${fontSize}px`
        );

        buildPages();

    }

    smaller.addEventListener("click", () => {

        updateFontSize(getFontSize() - 1);

    });

    larger.addEventListener("click", () => {

        updateFontSize(getFontSize() + 1);

    });

    reset.addEventListener("click", () => {

        fontSize = null;

        reader.style.removeProperty("--qn-font-size");

        buildPages();

    });


    /* ======================================
       Pagination helpers
       ====================================== */

    function getPageHeight() {

        return Math.max(
            300,
            Math.min(620, window.innerHeight * 0.68)
        );

    }

    function getArticleBlocks() {

        const blocks = [];

        for (const node of source.childNodes) {

            if (node.nodeType === Node.ELEMENT_NODE) {

                blocks.push(node);

            } else if (
                node.nodeType === Node.TEXT_NODE &&
                node.textContent.trim()
            ) {

                const paragraph = document.createElement("p");

                paragraph.textContent = node.textContent;

                blocks.push(paragraph);

            }

        }

        return blocks;

    }

    function cloneBlock(block) {

        const clone = block.cloneNode(true);

        // Avoid duplicate IDs between the original
        // article and its paginated presentation.

        clone.removeAttribute("id");

        clone.querySelectorAll("[id]").forEach(element => {

            element.removeAttribute("id");

        });

        return clone;

    }

    function createMeasurementContainer() {

        const measure = document.createElement("div");

        measure.className = source.className + " qn-measure";

        measure.lang = source.lang;
        measure.dir = source.dir;

        measure.style.width =
            `${readingArea.getBoundingClientRect().width}px`;

        measure.setAttribute("aria-hidden", "true");
        measure.inert = true;

        reader.appendChild(measure);

        return measure;

    }


    /* ======================================
       Build article pages
       ====================================== */

    function buildPages() {

        const oldStart = pages[currentPage]?.start ?? 0;

        const blocks = getArticleBlocks();

        const measure = createMeasurementContainer();

        const maximumHeight = getPageHeight();

        const newPages = [];

        let currentBlocks = [];
        let pageStart = 0;

        function finishPage() {

            if (currentBlocks.length === 0) return;

            newPages.push({

                start: pageStart,
                blocks: [...currentBlocks]

            });

            currentBlocks = [];

            measure.replaceChildren();

        }

        try {

            for (let index = 0; index < blocks.length; index++) {

                const block = blocks[index];

                const clone = cloneBlock(block);

                measure.appendChild(clone);

                // Keep a heading with the following block
                // whenever possible.

                const isHeading =
                    /^H[1-6]$/.test(block.tagName);

                let preview = null;

                if (isHeading && blocks[index + 1]) {

                    preview = cloneBlock(blocks[index + 1]);

                    measure.appendChild(preview);

                }

                const exceedsHeight =
                    measure.scrollHeight > maximumHeight;

                if (preview) {

                    preview.remove();

                }

                if (exceedsHeight && currentBlocks.length > 0) {

                    finishPage();

                    pageStart = index;

                    measure.appendChild(cloneBlock(block));

                }

                if (currentBlocks.length === 0) {

                    pageStart = index;

                }

                currentBlocks.push(block);

            }

            finishPage();

        } finally {

            measure.remove();

        }

        pages = newPages;

        // Preserve the reader's approximate position
        // after resizing or changing font size.

        currentPage = 0;

        for (let index = 0; index < pages.length; index++) {

            if (pages[index].start <= oldStart) {

                currentPage = index;

            }

        }

        modeButton.hidden = pages.length <= 1;

        renderReadingMode();

    }


    /* ======================================
       Display a page
       ====================================== */

    function renderPage(direction = null) {

        if (pages.length === 0) return;

        currentPage = Math.max(
            0,
            Math.min(currentPage, pages.length - 1)
        );

        page.replaceChildren(

            ...pages[currentPage].blocks.map(cloneBlock)

        );

        page.classList.remove(
            "qn-page-enter",
            "qn-page-back"
        );

        if (direction !== null) {

            // Restart the page-turn animation.

            void page.offsetWidth;

            const forwardAnimation =
                articleIsFarsi
                    ? "qn-page-back"
                    : "qn-page-enter";

            const backwardAnimation =
                articleIsFarsi
                    ? "qn-page-enter"
                    : "qn-page-back";

            page.classList.add(

                direction === "next"
                    ? forwardAnimation
                    : backwardAnimation

            );

        }

        previous.disabled = currentPage === 0;

        next.disabled = currentPage === pages.length - 1;

        const current =
            numberFormatter.format(currentPage + 1);

        const total =
            numberFormatter.format(pages.length);

        pageNumber.textContent = interfaceIsFarsi

            ? `صفحه ${current} از ${total}`

            : `Page ${current} of ${total}`;

        const percentage = Math.round(
            ((currentPage + 1) / pages.length) * 100
        );

        progressFill.style.width = `${percentage}%`;

        progress.setAttribute(
            "aria-valuenow",
            String(percentage)
        );

        ending.hidden = currentPage !== pages.length - 1;

    }


    /* ======================================
       Reading mode
       ====================================== */

    function renderReadingMode() {

        const usePagination =
            pages.length > 1 && !continuousMode;

        source.hidden = usePagination;

        page.hidden = !usePagination;

        pagination.hidden = !usePagination;

        progress.hidden = !usePagination;

        modeButton.textContent = continuousMode

            ? labels.paginated

            : labels.continuous;

        modeButton.setAttribute(
            "aria-pressed",
            String(continuousMode)
        );

        if (usePagination) {

            renderPage();

        } else {

            ending.hidden = false;

            page.replaceChildren();

        }

    }

    modeButton.addEventListener("click", () => {

        continuousMode = !continuousMode;

        renderReadingMode();

    });


    /* ======================================
       Previous and next page
       ====================================== */

    function changePage(direction) {

        if (continuousMode || pages.length <= 1) return;

        const target = direction === "next"

            ? currentPage + 1

            : currentPage - 1;

        if (target < 0 || target >= pages.length) return;

        currentPage = target;

        renderPage(direction);

        page.focus({ preventScroll: true });

        const reducedMotion = window.matchMedia(
            "(prefers-reduced-motion: reduce)"
        ).matches;

        toolbar.scrollIntoView({

            behavior: reducedMotion ? "instant" : "smooth",
            block: "start"

        });

    }

    previous.addEventListener("click", () => {

        changePage("previous");

    });

    next.addEventListener("click", () => {

        changePage("next");

    });


    /* ======================================
       Keyboard navigation
       ====================================== */

    reader.addEventListener("keydown", event => {

        if (continuousMode || pages.length <= 1) return;

        if (imageDialog?.open) return;

        if (event.altKey || event.ctrlKey || event.metaKey) return;

        if (
            event.target.closest(
                "input, textarea, select, button, a, [contenteditable]"
            )
        ) return;

        if (event.key === "ArrowRight") {

            event.preventDefault();

            changePage(
                articleIsFarsi ? "previous" : "next"
            );

        }

        if (event.key === "ArrowLeft") {

            event.preventDefault();

            changePage(
                articleIsFarsi ? "next" : "previous"
            );

        }

    });


    /* ======================================
       Responsive pagination
       ====================================== */

    window.addEventListener("resize", () => {

        window.clearTimeout(resizeTimer);

        resizeTimer = window.setTimeout(() => {

            buildPages();

        }, 180);

    });


    /* ======================================
       Initialize reader
       ====================================== */

    async function initializeReader() {

        if (document.fonts?.ready) {

            await document.fonts.ready;

        }

        buildPages();

        toolbar.hidden = false;

    }

    initializeReader().catch(error => {

        // Keep the original article readable
        // if pagination initialization fails.

        source.hidden = false;
        page.hidden = true;
        pagination.hidden = true;
        progress.hidden = true;
        toolbar.hidden = true;
        ending.hidden = false;

        console.error(
            "Article reader initialization failed:",
            error
        );

    });

})();
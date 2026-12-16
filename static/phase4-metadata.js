(() => {
  function initialize() {
    const granthaFilter = document.getElementById("grantha-register-filter");
    if (granthaFilter) {
      const cards = [...document.querySelectorAll(".grantha-result")];
      granthaFilter.addEventListener("change", () => {
        cards.forEach(card => {
          card.hidden = Boolean(granthaFilter.value) &&
            card.dataset.register !== granthaFilter.value;
        });
      });
    }

    const readerGrantha = document.getElementById("reader_grantha");
    const readerRegister = document.getElementById("reader_register");
    const roleFilter = document.getElementById("reader_discourse_role");
    if (readerGrantha && readerRegister) {
      const syncGranthaOptions = () => {
        const selected = readerGrantha.selectedOptions[0];
        if (selected && selected.value && readerRegister.value &&
            selected.dataset.register !== readerRegister.value) {
          readerGrantha.value = "";
        }
        [...readerGrantha.options].forEach(option => {
          option.hidden = Boolean(option.value && readerRegister.value &&
            option.dataset.register !== readerRegister.value);
        });
      };
      readerRegister.addEventListener("change", syncGranthaOptions);
      syncGranthaOptions();
    }

    if (roleFilter) {
      const applyRoleFilter = () => {
        document.querySelectorAll(".reader-group").forEach(group => {
          const cards = [...group.querySelectorAll(".reader-card")];
          cards.forEach(card => {
            card.hidden = Boolean(roleFilter.value) &&
              card.dataset.discourseRole !== roleFilter.value;
          });
          group.hidden = cards.length > 0 && cards.every(card => card.hidden);
        });
      };
      window.applyPhase4RoleFilter = applyRoleFilter;
      roleFilter.addEventListener("change", applyRoleFilter);
      applyRoleFilter();
      const readerResults = document.getElementById("readerResults");
      if (readerResults) {
        new MutationObserver(applyRoleFilter).observe(readerResults, {
          childList: true,
          subtree: true,
        });
      }
    }

    document.querySelectorAll("[data-vedic-toggle]").forEach(button => {
      button.addEventListener("click", () => {
        const comparison = button.parentElement.querySelector("[data-vedic-comparison]");
        if (!comparison) return;
        comparison.hidden = !comparison.hidden;
        button.setAttribute("aria-expanded", String(!comparison.hidden));
      });
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initialize, { once: true });
  } else {
    initialize();
  }
})();

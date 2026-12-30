document.addEventListener("DOMContentLoaded", () => {
  // Sticky navbar shadow
  const navbar = document.getElementById("navbar");
  const navToggle = document.getElementById("navToggle");
  const navLinks = document.getElementById("navLinks");
  const links = document.querySelectorAll(".nav-link[data-section]");

  const onScroll = () => {
    if (navbar) {
      navbar.classList.toggle("scrolled", window.scrollY > 24);
    }

    // Active section highlight
    let current = "beranda";
    const scrollPos = window.scrollY + 140;
    document.querySelectorAll("section[id]").forEach((sec) => {
      if (scrollPos >= sec.offsetTop) {
        current = sec.getAttribute("id");
      }
    });
    links.forEach((lnk) => {
      lnk.classList.toggle("active", lnk.dataset.section === current);
    });
  };

  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  // Mobile nav toggle
  if (navToggle && navLinks) {
    navToggle.addEventListener("click", () => {
      navLinks.classList.toggle("open");
    });
    links.forEach((lnk) => {
      lnk.addEventListener("click", () => navLinks.classList.remove("open"));
    });
  }

  // Scroll reveal
  const reveals = document.querySelectorAll(".reveal");
  if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("visible");
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.12 }
    );
    reveals.forEach((el) => observer.observe(el));
  } else {
    reveals.forEach((el) => el.classList.add("visible"));
  }

  // Portfolio Detail Modal
  const modal = document.getElementById("portfolioModal");
  const modalClose = document.getElementById("modalClose");
  const modalImg = document.getElementById("modalImg");
  const modalCat = document.getElementById("modalCat");
  const modalYear = document.getElementById("modalYear");
  const modalTitle = document.getElementById("modalTitle");
  const modalDesc = document.getElementById("modalDesc");
  const modalToolsWrap = document.getElementById("modalToolsWrap");
  const modalTools = document.getElementById("modalTools");
  const modalLink = document.getElementById("modalLink");

  const closeModal = () => {
    if (modal) modal.classList.remove("open");
  };

  document.querySelectorAll(".portfolio-card").forEach((card) => {
    card.addEventListener("click", () => {
      if (!modal) return;
      modalImg.src = card.dataset.image || "";
      modalImg.alt = card.dataset.title || "";
      modalCat.textContent = card.dataset.category || "";
      modalYear.textContent = card.dataset.year ? `Tahun ${card.dataset.year}` : "";
      modalTitle.textContent = card.dataset.title || "";
      modalDesc.textContent = card.dataset.description || "";

      if (card.dataset.tools) {
        modalTools.textContent = card.dataset.tools;
        modalToolsWrap.style.display = "block";
      } else {
        modalToolsWrap.style.display = "none";
      }

      if (card.dataset.url) {
        modalLink.href = card.dataset.url;
        modalLink.style.display = "inline-flex";
      } else {
        modalLink.style.display = "none";
      }

      modal.classList.add("open");
    });
  });

  if (modalClose) modalClose.addEventListener("click", closeModal);
  if (modal) {
    modal.addEventListener("click", (e) => {
      if (e.target === modal) closeModal();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeModal();
    });
  }

  // Toast helper
  const showToast = (message, type = "success") => {
    let container = document.getElementById("toastContainer");
    if (!container) {
      container = document.createElement("div");
      container.id = "toastContainer";
      container.className = "toast-container";
      document.body.appendChild(container);
    }
    const toast = document.createElement("div");
    toast.className = `toast ${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => {
      toast.style.opacity = "0";
      toast.style.transform = "translateY(10px)";
      toast.style.transition = "all 0.3s ease";
      setTimeout(() => toast.remove(), 300);
    }, 3800);
  };

  // Auto-hide server flash toasts
  document.querySelectorAll(".toast[data-autohide='true']").forEach((t) => {
    setTimeout(() => {
      t.style.opacity = "0";
      t.style.transform = "translateY(10px)";
      t.style.transition = "all 0.3s ease";
      setTimeout(() => t.remove(), 300);
    }, 4000);
  });

  // AJAX contact form submission
  const contactForm = document.getElementById("contactForm");
  if (contactForm) {
    contactForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const submitBtn = contactForm.querySelector("button[type='submit']");
      const originalHtml = submitBtn.innerHTML;
      submitBtn.disabled = true;
      submitBtn.innerHTML = "Mengirim...";

      try {
        const formData = new FormData(contactForm);
        const resp = await fetch(contactForm.action, {
          method: "POST",
          body: formData,
          headers: { "X-Requested-With": "XMLHttpRequest" },
        });
        const data = await resp.json();
        if (resp.ok && data.ok) {
          showToast(data.message, "success");
          contactForm.reset();
        } else {
          showToast(data.message || "Gagal mengirim pesan.", "error");
        }
      } catch {
        showToast("Terjadi gangguan koneksi. Silakan coba lagi.", "error");
      } finally {
        submitBtn.disabled = false;
        submitBtn.innerHTML = originalHtml;
      }
    });
  }
});

# 🛡️ Branch Protection Configuration

This document outlines the recommended branch protection rules for the École project to ensure code quality, security, and proper review processes.

## 🎯 Branch Strategy

### Main Branches
- **`main`** - Production-ready code, protected with strict rules
- **`develop`** - Integration branch for features, protected with moderate rules
- **`feature/*`** - Feature development branches, minimal protection
- **`hotfix/*`** - Emergency fixes, expedited review process

## 🔒 Protection Rules

### Main Branch (`main`)

**Required Status Checks:**
- ✅ `ci-checks / lint-and-test` (required)
- ✅ `ci-checks / security-scan` (required)
- ✅ `docker-validation / build-validation` (required)
- ✅ `docker-validation / integration-test` (required)
- ✅ `security-scan / sast-scan` (required)
- ✅ `security-scan / container-scan` (required)

**Branch Protection Settings:**
- ✅ Require pull request reviews before merging
- ✅ Require review from code owners
- ✅ Dismiss stale PR reviews when new commits are pushed
- ✅ Require status checks to pass before merging
- ✅ Require branches to be up to date before merging
- ✅ Require conversation resolution before merging
- ✅ Restrict pushes that create files larger than 100MB
- ✅ Block force pushes
- ✅ Block deletions

**Review Requirements:**
- **Minimum reviewers:** 2
- **Required reviewers:** 
  - At least 1 from `@ecole-team/backend-leads`
  - At least 1 from `@ecole-team/security-reviewers`
- **Auto-dismiss reviews:** Yes (on new commits)

### Develop Branch (`develop`)

**Required Status Checks:**
- ✅ `ci-checks / lint-and-test` (required)
- ✅ `ci-checks / security-scan` (required)
- ✅ `docker-validation / build-validation` (required)

**Branch Protection Settings:**
- ✅ Require pull request reviews before merging
- ✅ Require status checks to pass before merging
- ✅ Require branches to be up to date before merging
- ✅ Block force pushes
- ❌ Block deletions (allowed for cleanup)

**Review Requirements:**
- **Minimum reviewers:** 1
- **Required reviewers:** 
  - At least 1 from `@ecole-team/developers`
- **Auto-dismiss reviews:** No

### Feature Branches (`feature/*`)

**Required Status Checks:**
- ✅ `ci-checks / lint-and-test` (required)

**Branch Protection Settings:**
- ✅ Require status checks to pass before merging
- ❌ Require pull request reviews (optional)
- ❌ Block force pushes (allowed for development)
- ❌ Block deletions (allowed for cleanup)

## 🚀 Deployment Protection

### Staging Environment
- **Trigger:** Push to `develop` branch
- **Auto-deployment:** Yes (after all checks pass)
- **Rollback:** Automatic on failure

### Production Environment
- **Trigger:** Push to `main` branch or tagged release
- **Auto-deployment:** No (manual approval required)
- **Required approvals:** 2 (from production deployment team)
- **Rollback:** Manual process with automatic backup

## 👥 Team Permissions

### Repository Roles

**Admin (`@ecole-team/admins`)**
- Full repository access
- Can modify branch protection rules
- Can force merge in emergencies
- Can create and delete branches

**Maintainer (`@ecole-team/backend-leads`)**
- Push to protected branches (with PR)
- Review and approve PRs
- Manage issues and projects
- Cannot modify branch protection rules

**Developer (`@ecole-team/developers`)**
- Create feature branches
- Submit pull requests
- Review PRs (non-binding)
- Cannot push to protected branches directly

**Security Reviewer (`@ecole-team/security-reviewers`)**
- Required reviewer for security-sensitive changes
- Can approve/reject security-related PRs
- Access to security scan results
- Cannot push to protected branches directly

## 🔧 GitHub Settings Configuration

### Repository Settings
```yaml
# .github/settings.yml (for probot/settings)
repository:
  name: Projet-Taasisi
  description: "École - Parental Involvement Platform for Secondary Schools"
  private: true
  has_issues: true
  has_projects: true
  has_wiki: false
  has_downloads: false
  default_branch: main
  allow_squash_merge: true
  allow_merge_commit: false
  allow_rebase_merge: true
  delete_branch_on_merge: true

branches:
  - name: main
    protection:
      required_status_checks:
        strict: true
        contexts:
          - "ci-checks / lint-and-test"
          - "ci-checks / security-scan"
          - "docker-validation / build-validation"
          - "docker-validation / integration-test"
          - "security-scan / sast-scan"
      enforce_admins: false
      required_pull_request_reviews:
        required_approving_review_count: 2
        dismiss_stale_reviews: true
        require_code_owner_reviews: true
        dismissal_restrictions:
          users: []
          teams: ["ecole-team/admins"]
      restrictions:
        users: []
        teams: ["ecole-team/backend-leads"]
        apps: []
      allow_force_pushes: false
      allow_deletions: false

  - name: develop
    protection:
      required_status_checks:
        strict: true
        contexts:
          - "ci-checks / lint-and-test"
          - "ci-checks / security-scan"
          - "docker-validation / build-validation"
      enforce_admins: false
      required_pull_request_reviews:
        required_approving_review_count: 1
        dismiss_stale_reviews: false
        require_code_owner_reviews: false
      allow_force_pushes: false
      allow_deletions: false
```

## 🚨 Emergency Procedures

### Hotfix Process
1. Create `hotfix/*` branch from `main`
2. Implement critical fix
3. Create PR to `main` with `[HOTFIX]` label
4. Expedited review (1 reviewer minimum)
5. Deploy immediately after merge
6. Backport to `develop` branch

### Security Incident Response
1. Create `security/*` branch from `main`
2. Implement security fix
3. Create PR with `[SECURITY]` label
4. Required security team review
5. Deploy immediately after approval
6. Coordinate disclosure timeline

## 📊 Monitoring and Metrics

### Branch Protection Metrics
- PR merge time (target: < 24 hours)
- Review coverage (target: 100%)
- Failed status checks (target: < 5%)
- Security scan pass rate (target: 100%)

### Quality Gates
- Code coverage: > 80%
- Security vulnerabilities: 0 critical/high
- Docker build success: 100%
- Integration tests: 100% pass rate

## 🔄 Regular Reviews

### Monthly Review
- Branch protection effectiveness
- Team permissions audit
- Security scan results review
- Process improvement suggestions

### Quarterly Review
- Branch strategy evaluation
- Team structure updates
- Tool and integration updates
- Performance metrics analysis

---

## 📝 Implementation Checklist

- [ ] Configure branch protection rules in GitHub
- [ ] Set up team permissions and roles
- [ ] Configure required status checks
- [ ] Set up deployment environments
- [ ] Train team on new processes
- [ ] Document emergency procedures
- [ ] Set up monitoring and alerts
- [ ] Schedule regular reviews

**Last Updated:** $(date)
**Next Review:** $(date -d "+1 month")

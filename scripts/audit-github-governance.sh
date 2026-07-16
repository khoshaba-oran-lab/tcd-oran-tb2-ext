#!/usr/bin/env bash
set -Eeuo pipefail

readonly ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
readonly AUDIT_ROOT="${ROOT_DIR}/.audit"
readonly AUDIT_DIR="${AUDIT_ROOT}/github-governance"

readonly ORGANIZATION="khoshaba-oran-lab"
readonly REPOSITORY_NAME="tcd-oran-tb2-ext"
readonly REPOSITORY="${ORGANIZATION}/${REPOSITORY_NAME}"
readonly TEAM_SLUG="tb2-ext_develop"
readonly PROJECT_NUMBER="1"
readonly PROJECT_TITLE="Tb2-ext Software Development"
readonly PROJECT_NODE_ID="PVT_kwDOEgO9n84BdSrU"
readonly RULESET_NAME="protect-main"

pass_count=0
warn_count=0
fail_count=0
summary_printed=false

print_summary() {
  if [[ "${summary_printed}" == true ]]; then
    return
  fi

  summary_printed=true
  printf '\nSummary: PASS=%d WARN=%d FAIL=%d\n' \
    "${pass_count}" "${warn_count}" "${fail_count}"
}

pass() {
  pass_count=$((pass_count + 1))
  printf 'PASS  %s\n' "$*"
}

warn() {
  warn_count=$((warn_count + 1))
  printf 'WARN  %s\n' "$*"
}

fail() {
  fail_count=$((fail_count + 1))
  printf 'FAIL  %s\n' "$*" >&2
}

fatal() {
  trap - ERR
  fail "$*"
  print_summary
  exit 2
}

unexpected_error() {
  local exit_code=$1
  local line_number=$2

  trap - ERR
  fail "Unexpected command failure at script line ${line_number} (exit ${exit_code})"
  print_summary
  exit "${exit_code}"
}

trap 'unexpected_error $? $LINENO' ERR

require_command() {
  local command_name=$1

  if ! command -v "${command_name}" >/dev/null 2>&1; then
    fatal "Required command '${command_name}' is not installed or not on PATH"
  fi
  pass "Required command '${command_name}' is available"
}

prepare_audit_directory() {
  if [[ "${AUDIT_DIR}" != "${ROOT_DIR}/.audit/github-governance" ]]; then
    fatal "Refusing to recreate unexpected audit path: ${AUDIT_DIR}"
  fi
  if [[ -L "${AUDIT_ROOT}" || -L "${AUDIT_DIR}" ]]; then
    fatal "Refusing to use a symbolic link as the audit output directory"
  fi

  rm -rf -- "${AUDIT_DIR}"
  mkdir -p -- "${AUDIT_DIR}"
}

capture_json() {
  local output_file=$1
  local description=$2
  shift 2

  # Request stderr is deliberately suppressed: it is never allowed to expose a token.
  if ! "$@" >"${output_file}" 2>/dev/null; then
    fatal "GitHub query failed for ${description}; check 'gh auth status' and token scopes"
  fi

  if ! jq -e . "${output_file}" >/dev/null 2>&1; then
    fatal "Invalid JSON returned for ${description}; inspect ${output_file}"
  fi
}

jq_value() {
  local input_file=$1
  local filter=$2
  local description=$3
  local value

  if ! value="$(jq -r "${filter}" "${input_file}" 2>/dev/null)"; then
    fatal "jq failed while reading ${description} from ${input_file}"
  fi
  printf '%s' "${value}"
}

check_equal() {
  local description=$1
  local actual=$2
  local expected=$3

  if [[ "${actual}" == "${expected}" ]]; then
    pass "${description} (${actual})"
  else
    fail "${description}: expected '${expected}', found '${actual}'"
  fi
}

check_json() {
  local description=$1
  local input_file=$2
  local filter=$3
  local jq_status

  if jq -e "${filter}" "${input_file}" >/dev/null 2>&1; then
    pass "${description}"
    return
  else
    jq_status=$?
  fi

  if [[ ${jq_status} -eq 1 ]]; then
    fail "${description}"
  else
    fatal "jq failed while checking ${description} in ${input_file}"
  fi
}

check_project_field() {
  local field_name=$1
  local input_file=$2
  local jq_status

  if jq -e --arg name "${field_name}" \
    '.data.node.fields.nodes | any(.name == $name)' \
    "${input_file}" >/dev/null 2>&1; then
    pass "Project field '${field_name}' exists"
    return
  else
    jq_status=$?
  fi

  if [[ ${jq_status} -eq 1 ]]; then
    fail "Project field '${field_name}' exists"
  else
    fatal "jq failed while checking Project field '${field_name}'"
  fi
}

require_command gh
require_command jq
prepare_audit_directory

if ! gh auth status --hostname github.com >/dev/null 2>&1; then
  fatal "No valid active GitHub authentication for github.com; run 'gh auth login'"
fi
pass "GitHub CLI authentication is active"

printf '\nRepository and access\n'

readonly REPOSITORY_JSON="${AUDIT_DIR}/repository.json"
readonly TEAM_JSON="${AUDIT_DIR}/team.json"
readonly TEAM_REPOSITORY_JSON="${AUDIT_DIR}/team-repository.json"
readonly OKHOSHABA_MEMBERSHIP_JSON="${AUDIT_DIR}/membership-okhoshaba.json"
readonly KOSTYA_MEMBERSHIP_JSON="${AUDIT_DIR}/membership-kostyazavertaylo-dev.json"
readonly OKHOSHABA_PERMISSION_JSON="${AUDIT_DIR}/permission-okhoshaba.json"
readonly KOSTYA_PERMISSION_JSON="${AUDIT_DIR}/permission-kostyazavertaylo-dev.json"
readonly DIRECT_COLLABORATORS_JSON="${AUDIT_DIR}/direct-collaborators.json"

capture_json "${REPOSITORY_JSON}" "repository metadata" \
  gh api "repos/${REPOSITORY}"
capture_json "${TEAM_JSON}" "organization team" \
  gh api "orgs/${ORGANIZATION}/teams/${TEAM_SLUG}"
capture_json "${TEAM_REPOSITORY_JSON}" "team repository permission" \
  gh api -H "Accept: application/vnd.github.v3.repository+json" \
  "orgs/${ORGANIZATION}/teams/${TEAM_SLUG}/repos/${REPOSITORY}"
capture_json "${OKHOSHABA_MEMBERSHIP_JSON}" "okhoshaba team membership" \
  gh api "orgs/${ORGANIZATION}/teams/${TEAM_SLUG}/memberships/okhoshaba"
capture_json "${KOSTYA_MEMBERSHIP_JSON}" "kostyazavertaylo-dev team membership" \
  gh api "orgs/${ORGANIZATION}/teams/${TEAM_SLUG}/memberships/kostyazavertaylo-dev"
capture_json "${OKHOSHABA_PERMISSION_JSON}" "okhoshaba effective repository permission" \
  gh api "repos/${REPOSITORY}/collaborators/okhoshaba/permission"
capture_json "${KOSTYA_PERMISSION_JSON}" "kostyazavertaylo-dev effective repository permission" \
  gh api "repos/${REPOSITORY}/collaborators/kostyazavertaylo-dev/permission"
capture_json "${DIRECT_COLLABORATORS_JSON}" "direct repository collaborators" \
  gh api --paginate --slurp \
  "repos/${REPOSITORY}/collaborators?affiliation=direct&per_page=100"

check_equal "Repository visibility" \
  "$(jq_value "${REPOSITORY_JSON}" '.visibility' 'repository visibility')" "public"
check_equal "Repository archived state" \
  "$(jq_value "${REPOSITORY_JSON}" '.archived' 'repository archived state')" "false"
check_equal "Repository default branch" \
  "$(jq_value "${REPOSITORY_JSON}" '.default_branch' 'default branch')" "main"
check_equal "Issues enabled" \
  "$(jq_value "${REPOSITORY_JSON}" '.has_issues' 'Issues setting')" "true"
check_equal "Projects enabled" \
  "$(jq_value "${REPOSITORY_JSON}" '.has_projects' 'Projects setting')" "true"
check_json "Merge commits are disabled" \
  "${REPOSITORY_JSON}" '.allow_merge_commit == false'
check_json "Squash merge is enabled" \
  "${REPOSITORY_JSON}" '.allow_squash_merge == true'
check_json "Rebase merge is disabled" \
  "${REPOSITORY_JSON}" '.allow_rebase_merge == false'
check_json "Automatic head-branch deletion is enabled" \
  "${REPOSITORY_JSON}" '.delete_branch_on_merge == true'

check_equal "Team slug" \
  "$(jq_value "${TEAM_JSON}" '.slug' 'team slug')" "${TEAM_SLUG}"
check_json "Team has push/write access to the repository" \
  "${TEAM_REPOSITORY_JSON}" \
  '.permissions.push == true and (.permissions.admin // false) == false and (.permissions.maintain // false) == false'
check_json "okhoshaba is an active team maintainer" \
  "${OKHOSHABA_MEMBERSHIP_JSON}" \
  '.state == "active" and .role == "maintainer"'
check_json "kostyazavertaylo-dev is an active team member" \
  "${KOSTYA_MEMBERSHIP_JSON}" \
  '.state == "active" and .role == "member"'
check_equal "okhoshaba effective repository permission" \
  "$(jq_value "${OKHOSHABA_PERMISSION_JSON}" '.permission' 'okhoshaba permission')" "admin"
check_equal "kostyazavertaylo-dev effective repository permission" \
  "$(jq_value "${KOSTYA_PERMISSION_JSON}" '.permission' 'kostyazavertaylo-dev permission')" "write"
check_json "Expected developers have no direct collaborator access" \
  "${DIRECT_COLLABORATORS_JSON}" \
  '([.[][] | .login] | index("okhoshaba") == null) and ([.[][] | .login] | index("kostyazavertaylo-dev") == null)'
check_json "Expected developer access is inherited through tb2-ext_develop" \
  "${TEAM_REPOSITORY_JSON}" \
  '(.permissions.push == true)'

printf '\nBranch ruleset\n'

readonly RULESETS_JSON="${AUDIT_DIR}/rulesets.json"
readonly RULESET_JSON="${AUDIT_DIR}/ruleset-protect-main.json"

capture_json "${RULESETS_JSON}" "repository rulesets" \
  gh api --paginate --slurp "repos/${REPOSITORY}/rulesets?per_page=100"

ruleset_count="$(jq_value "${RULESETS_JSON}" \
  "[.[][] | select(.name == \"${RULESET_NAME}\")] | length" \
  "${RULESET_NAME} ruleset count")"

if [[ "${ruleset_count}" == "1" ]]; then
  pass "Exactly one '${RULESET_NAME}' ruleset exists"
else
  fail "Exactly one '${RULESET_NAME}' ruleset exists (found ${ruleset_count})"
fi

if [[ "${ruleset_count}" -gt 0 ]]; then
  ruleset_id="$(jq_value "${RULESETS_JSON}" \
    "[.[][] | select(.name == \"${RULESET_NAME}\")][0].id" \
    "${RULESET_NAME} ruleset ID")"
  capture_json "${RULESET_JSON}" "${RULESET_NAME} ruleset details" \
    gh api "repos/${REPOSITORY}/rulesets/${ruleset_id}"

  check_equal "Ruleset target" \
    "$(jq_value "${RULESET_JSON}" '.target' 'ruleset target')" "branch"
  check_equal "Ruleset enforcement" \
    "$(jq_value "${RULESET_JSON}" '.enforcement' 'ruleset enforcement')" "active"
  check_json "Ruleset applies to ~DEFAULT_BRANCH" \
    "${RULESET_JSON}" \
    '((.conditions.ref_name.include // []) | index("~DEFAULT_BRANCH") != null) and (((.conditions.ref_name.exclude // []) | length) == 0)'
  check_json "Ruleset protects against deletion" \
    "${RULESET_JSON}" 'any(.rules[]?; .type == "deletion")'
  check_json "Ruleset protects against non-fast-forward updates" \
    "${RULESET_JSON}" 'any(.rules[]?; .type == "non_fast_forward")'
  check_json "Ruleset requires pull requests" \
    "${RULESET_JSON}" 'any(.rules[]?; .type == "pull_request")'
  check_json "Ruleset requires linear history" \
    "${RULESET_JSON}" 'any(.rules[]?; .type == "required_linear_history")'
  check_json "Ruleset requires one approving review" \
    "${RULESET_JSON}" \
    'any(.rules[]?; .type == "pull_request" and .parameters.required_approving_review_count == 1)'
  check_json "Ruleset dismisses stale reviews after new pushes" \
    "${RULESET_JSON}" \
    'any(.rules[]?; .type == "pull_request" and .parameters.dismiss_stale_reviews_on_push == true)'
  check_json "Ruleset requires approval of the most recent reviewable push" \
    "${RULESET_JSON}" \
    'any(.rules[]?; .type == "pull_request" and .parameters.require_last_push_approval == true)'
  check_json "Ruleset requires review-thread resolution" \
    "${RULESET_JSON}" \
    'any(.rules[]?; .type == "pull_request" and .parameters.required_review_thread_resolution == true)'

  status_checks_jq_status=0
  if jq -e \
    'any(.rules[]?; .type == "required_status_checks" and ((.parameters.required_status_checks // []) | length > 0))' \
    "${RULESET_JSON}" >/dev/null 2>&1; then
    warn "Required CI status checks exist, but their contents are not enforced by this audit"
  else
    status_checks_jq_status=$?
    if [[ ${status_checks_jq_status} -eq 1 ]]; then
      warn "Required CI status checks are not configured (intentional current governance gap)"
    else
      fatal "jq failed while checking required CI status checks in ${RULESET_JSON}"
    fi
  fi
else
  fail "Ruleset protection details cannot be checked because '${RULESET_NAME}' was not found"
fi

printf '\nOrganization Project\n'

readonly PROJECT_VIEW_JSON="${AUDIT_DIR}/project-view.json"
readonly PROJECT_FIELDS_CLI_JSON="${AUDIT_DIR}/project-fields-cli.json"
readonly PROJECT_GRAPHQL_JSON="${AUDIT_DIR}/project-graphql.json"

capture_json "${PROJECT_VIEW_JSON}" "organization Project summary" \
  gh project view "${PROJECT_NUMBER}" --owner "${ORGANIZATION}" --format json
capture_json "${PROJECT_FIELDS_CLI_JSON}" "organization Project field list" \
  gh project field-list "${PROJECT_NUMBER}" --owner "${ORGANIZATION}" \
  --format json --limit 100

read -r -d '' project_query <<'GRAPHQL' || true
query ProjectGovernanceAudit($id: ID!) {
  node(id: $id) {
    ... on ProjectV2 {
      id
      number
      title
      public
      closed
      fields(first: 100) {
        totalCount
        nodes {
          __typename
          ... on ProjectV2Field {
            id
            name
            dataType
          }
          ... on ProjectV2SingleSelectField {
            id
            name
            options {
              id
              name
            }
          }
          ... on ProjectV2IterationField {
            id
            name
            configuration {
              duration
              startDay
              iterations {
                id
                title
                startDate
                duration
              }
              completedIterations {
                id
                title
                startDate
                duration
              }
            }
          }
        }
      }
      items(first: 1) {
        totalCount
      }
    }
  }
}
GRAPHQL

capture_json "${PROJECT_GRAPHQL_JSON}" "organization Project GraphQL details" \
  gh api graphql -f query="${project_query}" -F id="${PROJECT_NODE_ID}"

if jq -e '(.errors // []) | length > 0' "${PROJECT_GRAPHQL_JSON}" >/dev/null 2>&1; then
  fatal "GitHub GraphQL returned errors; inspect ${PROJECT_GRAPHQL_JSON}"
fi
if ! jq -e '.data.node != null' "${PROJECT_GRAPHQL_JSON}" >/dev/null 2>&1; then
  fatal "GitHub GraphQL did not return Project node ${PROJECT_NODE_ID}"
fi

check_equal "Project node ID" \
  "$(jq_value "${PROJECT_GRAPHQL_JSON}" '.data.node.id' 'Project node ID')" \
  "${PROJECT_NODE_ID}"
check_equal "Project number" \
  "$(jq_value "${PROJECT_GRAPHQL_JSON}" '.data.node.number' 'Project number')" \
  "${PROJECT_NUMBER}"
check_equal "Project title" \
  "$(jq_value "${PROJECT_GRAPHQL_JSON}" '.data.node.title' 'Project title')" \
  "${PROJECT_TITLE}"
check_equal "Project is public" \
  "$(jq_value "${PROJECT_GRAPHQL_JSON}" '.data.node.public' 'Project visibility')" "true"
check_json "Project is open" \
  "${PROJECT_GRAPHQL_JSON}" '.data.node.closed == false'
check_equal "Project field count" \
  "$(jq_value "${PROJECT_GRAPHQL_JSON}" '.data.node.fields.totalCount' 'Project field count')" "23"

for project_field in \
  "Status" \
  "Phase" \
  "Component" \
  "Iteration" \
  "Priority" \
  "Risk" \
  "Acceptance status" \
  "Start date" \
  "Target date" \
  "Estimated hours" \
  "Actual hours"; do
  check_project_field "${project_field}" "${PROJECT_GRAPHQL_JSON}"
done

# Options are read from GraphQL because gh project field-list may omit them.
check_json "Status options exactly match the governance baseline" \
  "${PROJECT_GRAPHQL_JSON}" \
  '([.data.node.fields.nodes[] | select(.name == "Status") | .options[]?.name] | sort) == (["Backlog", "Ready", "In Progress", "Blocked", "In review", "Done"] | sort)'
check_json "Iteration duration is 14 days" \
  "${PROJECT_GRAPHQL_JSON}" \
  'any(.data.node.fields.nodes[]; .name == "Iteration" and .configuration.duration == 14)'
check_json "Iteration schedule matches Iterations 1 through 6" \
  "${PROJECT_GRAPHQL_JSON}" \
  '([.data.node.fields.nodes[] | select(.name == "Iteration") | ((.configuration.completedIterations // []) + (.configuration.iterations // []))[] | {title, startDate, duration}] | sort_by(.title)) == ([{"title":"Iteration 1","startDate":"2026-07-13","duration":14},{"title":"Iteration 2","startDate":"2026-07-27","duration":14},{"title":"Iteration 3","startDate":"2026-08-10","duration":14},{"title":"Iteration 4","startDate":"2026-08-24","duration":14},{"title":"Iteration 5","startDate":"2026-09-07","duration":14},{"title":"Iteration 6","startDate":"2026-09-21","duration":14}] | sort_by(.title))'

project_item_count="$(jq_value "${PROJECT_GRAPHQL_JSON}" \
  '.data.node.items.totalCount' 'Project item count')"
if [[ "${project_item_count}" =~ ^[0-9]+$ ]]; then
  pass "Project item count is ${project_item_count} (zero is acceptable)"
else
  fail "Project item count is not a non-negative integer (found '${project_item_count}')"
fi

print_summary
printf 'Raw JSON: %s\n' "${AUDIT_DIR}"

if [[ ${fail_count} -gt 0 ]]; then
  exit 1
fi

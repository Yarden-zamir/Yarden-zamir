#!/usr/bin/env bash
# Sends the totals that only Yarden's own GitHub login can see to the repository variable ACCOUNT_NUMBERS.
# Runs twice a day from cron on a machine where `gh` is signed in. It sends numbers and dates and never a name,
# and the login never leaves that machine. If it stops, the page shows "old numbers" after 3 days.
set -euo pipefail
since=$(date -u -d '365 days ago' +%FT%TZ)
grave=$(date -u -d '730 days ago' +%FT%TZ)
id=$(gh api graphql -f query='{viewer{id}}' --jq .data.viewer.id)
numbers=$(gh api graphql -F id="$id" -f query='query($id:ID!){viewer{
  followers{totalCount} pullRequests{totalCount} issues{totalCount}
  repositoriesContributedTo(first:1,contributionTypes:[COMMIT,ISSUE,PULL_REQUEST,REPOSITORY]){totalCount}
  contributionsCollection{totalCommitContributions totalPullRequestReviewContributions}
  repositories(first:100,privacy:PRIVATE,ownerAffiliations:OWNER,isFork:false){nodes{databaseId createdAt stargazerCount releases{totalCount}
    defaultBranchRef{target{... on Commit{history(first:1,author:{id:$id}){nodes{committedDate}}}}}}}}}' |
  jq -ce --arg since "$since" --arg grave "$grave" '.data.viewer | .repositories.nodes as $r | {
    at: (now | todate),
    # The last commit of each private repository, by its number. It only puts the sites in order.
    private_last: ([$r[] | {key: (.databaseId | tostring), value: (.defaultBranchRef.target.history.nodes[0].committedDate // "")}] | from_entries),
    data: {
      commits: .contributionsCollection.totalCommitContributions, reviews: .contributionsCollection.totalPullRequestReviewContributions,
      pull_requests: .pullRequests.totalCount, issues: .issues.totalCount,
      contributed_to: .repositoriesContributedTo.totalCount, followers: .followers.totalCount,
      private_stars: ([$r[].stargazerCount] | add // 0), private_releases: ([$r[].releases.totalCount] | add // 0),
      private_new: ([$r[] | select(.createdAt > $since)] | length),
      private_grave: ([$r[] | select(.createdAt < $grave and ((.defaultBranchRef.target.history.nodes[0].committedDate // "") < $grave))] | length)
    }}')
gh variable set ACCOUNT_NUMBERS --repo Yarden-zamir/Yarden-zamir --body "$numbers"
# GitHub starts a scheduled run hours late, or not at all. So this machine starts the drawing, and the schedule is the backup.
gh workflow run profile.yml --repo Yarden-zamir/Yarden-zamir --ref main
echo "$numbers"

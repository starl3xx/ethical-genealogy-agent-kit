# Two Records, or One Voice Twice?

Three records name the same father. That can be good proof. It can also be one person who said the same thing three times. This page is for you and for your agents. The family in the examples is invented.

## 1. Who knew it?

Ask this for one detail and not for the whole record. Here the detail is: *Ole was the father of Lars Solheim.*

| Record | Who gave this detail? | Did they see it? |
| --- | --- | --- |
| Death certificate of Lars, 1931 | His daughter Kari | No. She heard it at home. |
| His obituary, two days later | The family, so most likely Kari again | No |
| A family tree on a website | It cites the obituary | No |
| His baptism, 1870 | His parents, to the minister | Yes |

That is four records and two voices. Without the baptism, it is one voice.

- **A copy adds no voice.** An index, a transcript, a second scan and a translation all go back to one entry. They help you to read a hard word, and that is all.
- **One person can stand behind many records.** Look for the informant on a death certificate, for the person who placed the notice, and for the person who sent the tree.
- **A book can repeat a record,** and a second book can repeat the first. Look at the footnotes.
- **You cannot find out who said it?** Write “not known”. Do not count it as a second voice.

## 2. One paper, two kinds of detail

The death certificate of Lars is strong for the day of his death, because a doctor wrote that down. It is weak for his birth, 61 years earlier. So do not ask “Is this a good source?”. Ask “Is it a good source for this?”.

## 3. When two voices disagree

1. **Is it the same person?** Compare the place, the age, the witnesses and the role beside each name. Two entries that disagree are often about two people.
2. **Who could know it better?** Somebody who was there, soon after the day, comes before somebody who heard about it.
3. **Do not count votes.** Ten copies of a mistake do not beat one good entry.
4. **Keep both.** Write down what each one says, and where it says so.
5. **Two people still fit?** Leave the link open. Write down which record could decide it, for example a will that names the child.

## 4. In the kit

In the [claim list](ETHICAL_ARCHIVE_PLAYBOOK.md#the-claim-list-a-statement-with-the-words-of-its-source), `--origin` is the voice. When one person gave a detail to two records, write the same origin for both:

```bash
python3 tools/claims.py add "Ole Solheim is the father of Lars Solheim." --kind parent --source CERT1 \
  --quote "Father: Ole Solheim" --text transcripts/CERT1.txt --origin "Told by his daughter Kari, 1931"
python3 tools/claims.py add --to K001 --source OBIT1 \
  --quote "son of the late Ole Solheim" --text transcripts/OBIT1.txt --origin "Told by his daughter Kari, 1931"
python3 tools/claims.py set K001 proved
```

```text
REFUSED: K001 stays open. A parent link needs sources from two different origins. This one has one: Told by his daughter Kari, 1931 (CERT1, OBIT1: they count as one). Add a source that goes back to another record (python3 tools/claims.py add --to K001 --source ...), or say why one is enough: --one-origin-because "..."
```

The tool compares the origins as you wrote them. It cannot know that Kari stands behind both records. You or your agent must find that out.

**Before you share what you found,** see [Before you share a branch online](PRIVACY_AND_ZERO_LEAKS.md#before-you-share-a-branch-online).

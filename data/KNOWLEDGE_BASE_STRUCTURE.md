# Amsterdam Advisor - Knowledge Base Structure

## Organization

### By Topic
```
data/
├── daily_life/
│   ├── transport.md
│   ├── food_culture.md
│   ├── neighborhoods.md
│   └── social.md
├── housing/
│   ├── market.md
│   ├── legal.md
│   ├── utilities.md
│   └── process.md
├── finance/
│   ├── taxes_30_ruling.md
│   ├── cost_of_living.md
│   ├── banking.md
│   └── insurance.md
└── legal_resources/
    ├── visa_residency.md
    ├── labor_rights.md
    └── health_system.md
```

### Data Types
1. **Facts**: Laws, prices, dates, procedures
2. **Advice**: How-to guides, tips, warnings
3. **Context**: Cultural notes, neighborhood feel, personal experience

## Content Requirements

Each file should have:
- Clear sections
- Specific info (not generic)
- Links to official sources
- Local insights (as if lived there)

## Example Content: Housing Market

```markdown
# Amsterdam Housing Market (2024)

## Prices by Neighborhood

### De Pijp
- Studio: €1200-1500/month
- 1-bedroom: €1500-2000/month
- Vibe: Young professionals, busy market, expensive
- Reality: Competition fierce, viewings book up in minutes

### Jordaan  
- Studio: €1000-1300/month
- 1-bedroom: €1300-1700/month
- Vibe: Artist neighborhood, quieter, character
- Reality: Charming but lacking modern amenities

### Oost
- Studio: €1100-1400/month
- 1-bedroom: €1400-1900/month
- Vibe: Parks, expats, international feel
- Reality: Good for families, Dutch families also live here
```

## Data Sources

### Official (for accuracy)
- IND.nl (immigration law)
- Belastingdienst.nl (tax)
- Amsterdam.nl (municipality)
- Funda.nl (housing market data)

### Community (for context)
- Reddit r/Amsterdam
- Expatica guides
- Internations.org (expat network)
- Neighborhood Facebook groups

### Manual (local knowledge)
- Neighborhood guides from residents
- Cost of living breakdowns
- Cultural observations
- Process walkthroughs

## Metadata Schema

Each document chunk tagged with:
```json
{
  "source": "housing/market.md",
  "topic": "housing",
  "subtopic": "prices",
  "neighborhood": "de-pijp",
  "type": "fact|advice|legal|cultural",
  "confidence": "official|community|local",
  "last_updated": "2024-06-08"
}
```

## Sample Coverage

### V1 Minimum
- [ ] 5-10 housing articles (market, legal, neighborhoods)
- [ ] 5-10 finance articles (30% ruling, taxes, budgets)
- [ ] 5 daily life articles (transport, food, social)
- [ ] 5 legal/administrative articles (visa, labor, health)

Total: ~25 substantial articles = 10,000-15,000 tokens

### Growth
- User feedback → new topics
- Seasonal info (winter heating costs, summer events)
- Legal changes (new policies)
- Market updates (rent prices)

## Next: Create Initial Files

Starting with:
1. `finance/taxes_30_ruling.md` - Most legalistic, clear criteria
2. `housing/market.md` - Concrete data, neighborhood vibes
3. `daily_life/transport.md` - Practical, frequently asked
4. `housing/process.md` - How-to for renting
5. `finance/cost_of_living.md` - Budget breakdowns
